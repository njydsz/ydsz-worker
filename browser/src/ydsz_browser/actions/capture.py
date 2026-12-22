"""Screenshot capture action with bounded anti-hang timeout & multimodal output.

Writes an image to disk and returns its path. By default the raw base64 payload
is **not** returned to callers — base64 strings are large and costly to push
through agent toolchains, and the file path is what downstream renderers
(file_preview, dashboards, MCP clients) need anyway. Pass
``return_base64=True`` when a multimodal model needs the inline image.

Output location precedence:

1. Explicit ``path=`` argument (absolute → as-is, relative → under
   ``settings.screenshots_dir``)
2. ``settings.screenshots_dir / Ydsz-<timestamp_ms>.<ext>``

Optional flags:

- ``image_format`` / ``quality`` — ``png`` (default) or ``jpeg`` captured with
  a quality clamped to 10–100.
- ``full_page=True`` — capture the entire scrollable page using
  ``Page.getLayoutMetrics().cssContentSize`` to size the clip rectangle.
  **Use sparingly.** Real-world pages scroll for many screens (10+ viewports
  is typical), so ``full_page`` images are huge and rarely useful for agents
  trying to locate one element — prefer the viewport default plus targeted
  scrolling. ``full_page`` is appropriate only when the caller explicitly
  needs a single-image archival/regression capture.
- ``element_ref="..."`` — clip to one element's bounding box. Mutually
  exclusive with ``full_page`` (element_ref wins to keep behavior
  predictable).
- ``timeout_s`` — bounded CDP timeout. Linux headless Chrome can hang on
  ``Page.captureScreenshot`` for background tabs; on timeout the target is
  brought to front and the capture retried once so the session never stalls
  indefinitely.

The action also enriches ``ToolResult.metadata`` with the page ``url`` and
``title`` so the caller can surface them without an extra ``Runtime.evaluate``.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from pathlib import Path
from typing import Any, Literal

from ydsz_browser.cdp.client import CDPClient, CDPSessionError
from ydsz_browser.dom.refs import RefCache
from ydsz_browser.models import ActionMetrics, ToolResult
from ydsz_browser.settings import YdszBrowserSettings
from ydsz_browser.settings import settings as _default_settings

logger = logging.getLogger(__name__)

_SCREENSHOT_TIMEOUT_S = 5.0


def _resolve_path(
    path: str | Path | None,
    cfg: YdszBrowserSettings,
    *,
    ext: str = "png",
) -> Path:
    """Compute the destination path for a screenshot."""
    base = Path(cfg.screenshots_dir)
    if path:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = base / candidate
        candidate.parent.mkdir(parents=True, exist_ok=True)
        return candidate
    base.mkdir(parents=True, exist_ok=True)
    return base / f"Ydsz-{int(time.time() * 1000)}.{ext}"


async def _page_context(client: CDPClient) -> dict[str, str]:
    """Return ``{"url": ..., "title": ...}`` via a single Runtime.evaluate.

    Failures are non-fatal — we just return empty strings.
    """
    try:
        info = await client.send(
            "Runtime.evaluate",
            {
                "expression": (
                    "JSON.stringify({url: location.href, title: document.title})"
                ),
                "returnByValue": True,
            },
        )
        raw = info.get("result", {}).get("value", "{}")
        data = json.loads(raw) if isinstance(raw, str) else {}
        return {
            "url": str(data.get("url", "")),
            "title": str(data.get("title", "")),
        }
    except Exception:  # pylint: disable=broad-except
        return {"url": "", "title": ""}


async def _capture_with_fallback(
    client: CDPClient,
    params: dict[str, Any],
    *,
    timeout_s: float = _SCREENSHOT_TIMEOUT_S,
) -> dict[str, Any]:
    """Run ``Page.captureScreenshot`` with a bounded timeout and hidden-tab fallback.

    Linux headless Chrome can hang on ``Page.captureScreenshot`` for background
    tabs. If the first attempt times out, bring the target to front and retry
    once so the session never stalls indefinitely.
    """
    try:
        return await asyncio.wait_for(
            client.send("Page.captureScreenshot", params),
            timeout=timeout_s,
        )
    except (asyncio.TimeoutError, CDPSessionError) as first_exc:
        logger.debug(
            "Page.captureScreenshot timed out/failed (%s); "
            "attempting bringToFront retry",
            first_exc,
        )
        try:
            await asyncio.wait_for(
                client.send("Page.bringToFront", {}),
                timeout=2.0,
            )
            return await asyncio.wait_for(
                client.send("Page.captureScreenshot", params),
                timeout=timeout_s,
            )
        except Exception as retry_exc:  # noqa: BLE001  # pylint: disable=broad-except
            raise CDPSessionError(
                f"Screenshot timed out after {timeout_s:.1f}s "
                f"(hidden tab fallback failed: {retry_exc})"
            ) from first_exc


async def screenshot(
    client: CDPClient,
    ref_cache: RefCache,
    crop: bool = False,
    element_ref: str | None = None,
    full_page: bool = False,
    path: str | Path | None = None,
    settings: YdszBrowserSettings | None = None,
    *,
    image_format: Literal["png", "jpeg"] = "png",
    quality: int = 80,
    return_base64: bool = False,
    timeout_s: float = _SCREENSHOT_TIMEOUT_S,
) -> ToolResult:
    """Capture a screenshot, write it to disk, and return its path.

    Args:
        client: Connected CDP client for the active page.
        ref_cache: Ref cache for ``element_ref`` lookup.
        crop: Reserved for future use; currently has no independent effect.
        element_ref: If set, crop to the bounding box of this element ref.
            Takes precedence over ``full_page``.
        full_page: If True (and ``element_ref`` is unset), capture the full
            scrollable page, not just the visible viewport. **Default False
            — almost always leave it that way.** Modern landing pages
            routinely scroll for 10+ viewports; a ``full_page`` image is
            then several MB of mostly-empty visual noise that drowns
            agents in tokens. Reserve ``full_page=True`` for archival /
            visual-regression captures where a single image is the
            explicit deliverable.
        path: Optional output path. Absolute paths used verbatim; relative
            paths resolve under ``settings.screenshots_dir``.
        settings: :class:`YdszBrowserSettings` override. Defaults to the module
            singleton (env-driven).
        image_format: ``png`` (default) or ``jpeg``.
        quality: JPEG quality, clamped to 10–100. Ignored for PNG.
        return_base64: Include the raw base64 payload in
            ``metadata["base64_data"]`` for multimodal callers.
        timeout_s: Bounded CDP timeout; a timed-out capture retries once after
            bringing the target to front.

    Returns:
        :class:`ToolResult` whose ``content`` is the absolute path string of
        the saved image. ``metadata`` carries ``{"url", "title", "full_page",
        "element_ref", "width", "height", "size_kb", "path", "mime_type"}``
        (plus ``base64_data`` when requested) so callers can render context
        without a follow-up CDP call.
    """
    cfg = settings or _default_settings
    start = time.monotonic()
    params: dict[str, Any] = {"format": image_format}
    if image_format == "jpeg":
        params["quality"] = max(10, min(int(quality), 100))

    width = 0
    height = 0

    if element_ref is not None:
        entry = ref_cache.lookup_entry(element_ref)
        node_params: dict[str, int]
        if entry is not None and entry.backend_node_id > 0:
            node_params = {"backendNodeId": entry.backend_node_id}
        else:
            node_id = ref_cache.lookup(element_ref)
            if node_id is None:
                raise CDPSessionError(
                    f"Ref '{element_ref}' not found. Call dom_tree() first."
                )
            node_params = {"nodeId": node_id}
        box = await client.send("DOM.getBoxModel", node_params)
        model = box.get("model", {})
        content_pts = model.get("content", [0, 0, 100, 0, 100, 100, 0, 100])
        x = min(content_pts[0::2])
        y = min(content_pts[1::2])
        width = max(content_pts[0::2]) - x
        height = max(content_pts[1::2]) - y
        params["clip"] = {
            "x": x,
            "y": y,
            "width": width,
            "height": height,
            "scale": 1,
        }
    elif full_page:
        metrics = await client.send("Page.getLayoutMetrics", {})
        css = metrics.get("cssContentSize") or metrics.get("contentSize") or {}
        width = int(css.get("width", 0)) or 0
        height = int(css.get("height", 0)) or 0
        if width > 0 and height > 0:
            params["clip"] = {
                "x": 0,
                "y": 0,
                "width": width,
                "height": height,
                "scale": 1,
            }
            params["captureBeyondViewport"] = True

    result = await _capture_with_fallback(client, params, timeout_s=timeout_s)
    raw_b64: str = result.get("data", "")
    if not raw_b64:
        return ToolResult(
            success=False,
            content="",
            error="Page.captureScreenshot returned empty data",
            metrics=ActionMetrics(
                action="screenshot",
                duration_ms=int((time.monotonic() - start) * 1000),
                dom_nodes_scanned=0,
                estimated_tokens=0,
            ),
        )

    img_bytes = base64.b64decode(raw_b64)
    ext = "jpg" if image_format == "jpeg" else "png"
    target = _resolve_path(path, cfg, ext=ext)
    target.write_bytes(img_bytes)

    if width == 0 and height == 0:
        try:
            metrics_resp = await client.send("Page.getLayoutMetrics", {})
            vp = (
                metrics_resp.get("cssVisualViewport")
                or metrics_resp.get("visualViewport")
                or {}
            )
            width = int(vp.get("clientWidth") or vp.get("width") or 0)
            height = int(vp.get("clientHeight") or vp.get("height") or 0)
        except Exception:  # pylint: disable=broad-except
            pass

    ctx = await _page_context(client)
    metadata: dict[str, object] = {
        "path": str(target),
        "url": ctx["url"],
        "title": ctx["title"],
        "full_page": bool(full_page and element_ref is None),
        "element_ref": element_ref,
        "width": width,
        "height": height,
        "size_kb": len(img_bytes) // 1024,
        "mime_type": "image/jpeg" if image_format == "jpeg" else "image/png",
    }
    if return_base64:
        metadata["base64_data"] = raw_b64

    return ToolResult(
        success=True,
        content=str(target),
        metrics=ActionMetrics(
            action="screenshot",
            duration_ms=int((time.monotonic() - start) * 1000),
            dom_nodes_scanned=0,
            estimated_tokens=0,
            screenshot_size_kb=len(img_bytes) // 1024,
        ),
        metadata=metadata,
    )
