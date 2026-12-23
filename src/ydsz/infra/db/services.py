"""Database services — RepoBundle and SharedServices DI container."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ydsz.config import YdszConfig
from ydsz.infra.db.pool import DatabasePool
from ydsz.infra.db.repos.agents import AgentRepo
from ydsz.infra.db.repos.audit import AuditRepo
from ydsz.infra.db.repos.auth_challenges import AuthChallengeRepo
from ydsz.infra.db.repos.backends import BackendRepo
from ydsz.infra.db.repos.bridge_connections import BridgeConnectionRepo
from ydsz.infra.db.repos.care_push import CarePushRepo
from ydsz.infra.db.repos.channels import ChannelRepo
from ydsz.infra.db.repos.connectors import ConnectorRepo
from ydsz.infra.db.repos.control_files import ControlFileRepo
from ydsz.infra.db.repos.cron import CronJobRepo
from ydsz.infra.db.repos.cron_runs import CronRunRepo
from ydsz.infra.db.repos.invites import InviteRepo
from ydsz.infra.db.repos.knowledge import KnowledgeRepo
from ydsz.infra.db.repos.proactive_care_config import ProactiveCareConfigRepo
from ydsz.infra.db.repos.profile_avatars import ProfileAvatarRepo
from ydsz.infra.db.repos.providers import ProviderRepo
from ydsz.infra.db.repos.published_experts import PublishedExpertRepo
from ydsz.infra.db.repos.resource_group_grants import ResourceGroupGrantRepo
from ydsz.infra.db.repos.secrets import SecretRepo
from ydsz.infra.db.repos.sessions import SessionRepo
from ydsz.infra.db.repos.settings import SettingsRepo
from ydsz.infra.db.repos.skill_packages import SkillPackageRepo
from ydsz.infra.db.repos.sso import SsoRepo
from ydsz.infra.db.repos.thread_messages import ThreadMessageRepo
from ydsz.infra.db.repos.thread_shares import ThreadShareRepo
from ydsz.infra.db.repos.threads import ThreadRepo
from ydsz.infra.db.repos.trajectory_events import TrajectoryEventRepo
from ydsz.infra.db.repos.usage import UsageRepo
from ydsz.infra.db.repos.user_group_members import UserGroupMemberRepo
from ydsz.infra.db.repos.user_groups import UserGroupRepo
from ydsz.infra.db.repos.user_policies import UserPolicyRepo
from ydsz.infra.db.repos.user_recovery_codes import UserRecoveryCodeRepo
from ydsz.infra.db.repos.user_totp import UserTotpRepo
from ydsz.infra.db.repos.user_webauthn import UserWebauthnRepo
from ydsz.infra.db.repos.users import UserRepo
from ydsz.infra.db.repos.voice_providers import VoiceProviderRepo
from ydsz.infra.utils.paths import PathLayout


@dataclass(frozen=True)
class RepoBundle:
    db: DatabasePool

    user_repo: UserRepo
    user_policy_repo: UserPolicyRepo
    invite_repo: InviteRepo
    agent_repo: AgentRepo
    provider_repo: ProviderRepo
    channel_repo: ChannelRepo
    cron_repo: CronJobRepo
    session_repo: SessionRepo
    thread_repo: ThreadRepo
    thread_message_repo: ThreadMessageRepo
    thread_share_repo: ThreadShareRepo
    trajectory_event_repo: TrajectoryEventRepo
    secret_repo: SecretRepo
    audit_repo: AuditRepo
    usage_repo: UsageRepo
    settings_repo: SettingsRepo
    storage_backend_repo: BackendRepo
    bridge_connection_repo: BridgeConnectionRepo
    connector_repo: ConnectorRepo
    skill_package_repo: SkillPackageRepo
    published_expert_repo: PublishedExpertRepo
    knowledge_repo: KnowledgeRepo
    voice_provider_repo: VoiceProviderRepo
    care_push_repo: CarePushRepo
    proactive_care_config_repo: ProactiveCareConfigRepo
    sso_repo: SsoRepo
    control_file_repo: ControlFileRepo
    cron_run_repo: CronRunRepo
    profile_avatar_repo: ProfileAvatarRepo
    user_totp_repo: UserTotpRepo
    user_webauthn_repo: UserWebauthnRepo
    user_recovery_code_repo: UserRecoveryCodeRepo
    auth_challenge_repo: AuthChallengeRepo
    user_group_repo: UserGroupRepo
    user_group_member_repo: UserGroupMemberRepo
    resource_group_grant_repo: ResourceGroupGrantRepo

    @classmethod
    def from_pool(cls, db: DatabasePool) -> RepoBundle:
        return cls(
            db=db,
            user_repo=UserRepo(db),
            user_policy_repo=UserPolicyRepo(db),
            invite_repo=InviteRepo(db),
            agent_repo=AgentRepo(db),
            provider_repo=ProviderRepo(db),
            channel_repo=ChannelRepo(db),
            cron_repo=CronJobRepo(db),
            session_repo=SessionRepo(db),
            thread_repo=ThreadRepo(db),
            thread_message_repo=ThreadMessageRepo(db),
            thread_share_repo=ThreadShareRepo(db),
            trajectory_event_repo=TrajectoryEventRepo(db),
            secret_repo=SecretRepo(db),
            audit_repo=AuditRepo(db),
            usage_repo=UsageRepo(db),
            settings_repo=SettingsRepo(db),
            storage_backend_repo=BackendRepo(db),
            bridge_connection_repo=BridgeConnectionRepo(db),
            connector_repo=ConnectorRepo(db),
            skill_package_repo=SkillPackageRepo(db),
            published_expert_repo=PublishedExpertRepo(db),
            knowledge_repo=KnowledgeRepo(db),
            voice_provider_repo=VoiceProviderRepo(db),
            care_push_repo=CarePushRepo(db),
            proactive_care_config_repo=ProactiveCareConfigRepo(db),
            sso_repo=SsoRepo(db),
            control_file_repo=ControlFileRepo(db),
            cron_run_repo=CronRunRepo(db),
            profile_avatar_repo=ProfileAvatarRepo(db),
            user_totp_repo=UserTotpRepo(db),
            user_webauthn_repo=UserWebauthnRepo(db),
            user_recovery_code_repo=UserRecoveryCodeRepo(db),
            auth_challenge_repo=AuthChallengeRepo(db),
            user_group_repo=UserGroupRepo(db),
            user_group_member_repo=UserGroupMemberRepo(db),
            resource_group_grant_repo=ResourceGroupGrantRepo(db),
        )


@dataclass(frozen=True)
class SharedServices:
    paths: PathLayout
    config: YdszConfig
    repos: RepoBundle

    @property
    def db(self) -> DatabasePool:
        return self.repos.db

    @property
    def user_repo(self) -> UserRepo:
        return self.repos.user_repo

    @property
    def user_policy_repo(self) -> UserPolicyRepo:
        return self.repos.user_policy_repo

    @property
    def profile_avatar_repo(self) -> ProfileAvatarRepo:
        return self.repos.profile_avatar_repo

    def avatars(self, kind: str) -> Any:
        from ydsz.infra.users.profile_avatar import AvatarNamespace  # noqa: PLC0415

        return AvatarNamespace(self.paths.root / "avatars", kind)

    @property
    def user_totp_repo(self) -> UserTotpRepo:
        return self.repos.user_totp_repo

    @property
    def user_webauthn_repo(self) -> UserWebauthnRepo:
        return self.repos.user_webauthn_repo

    @property
    def user_recovery_code_repo(self) -> UserRecoveryCodeRepo:
        return self.repos.user_recovery_code_repo

    @property
    def auth_challenge_repo(self) -> AuthChallengeRepo:
        return self.repos.auth_challenge_repo

    @property
    def user_group_repo(self) -> UserGroupRepo:
        return self.repos.user_group_repo

    @property
    def user_group_member_repo(self) -> UserGroupMemberRepo:
        return self.repos.user_group_member_repo

    @property
    def resource_group_grant_repo(self) -> ResourceGroupGrantRepo:
        return self.repos.resource_group_grant_repo

    @property
    def invite_repo(self) -> InviteRepo:
        return self.repos.invite_repo

    @property
    def agent_repo(self) -> AgentRepo:
        return self.repos.agent_repo

    @property
    def provider_repo(self) -> ProviderRepo:
        return self.repos.provider_repo

    @property
    def channel_repo(self) -> ChannelRepo:
        return self.repos.channel_repo

    @property
    def cron_repo(self) -> CronJobRepo:
        return self.repos.cron_repo

    @property
    def session_repo(self) -> SessionRepo:
        return self.repos.session_repo

    @property
    def thread_repo(self) -> ThreadRepo:
        return self.repos.thread_repo

    @property
    def thread_message_repo(self) -> ThreadMessageRepo:
        return self.repos.thread_message_repo

    @property
    def thread_share_repo(self) -> ThreadShareRepo:
        return self.repos.thread_share_repo

    @property
    def trajectory_event_repo(self) -> TrajectoryEventRepo:
        return self.repos.trajectory_event_repo

    @property
    def secret_repo(self) -> SecretRepo:
        return self.repos.secret_repo

    @property
    def audit_repo(self) -> AuditRepo:
        return self.repos.audit_repo

    @property
    def usage_repo(self) -> UsageRepo:
        return self.repos.usage_repo

    @property
    def settings_repo(self) -> SettingsRepo:
        return self.repos.settings_repo

    @property
    def storage_backend_repo(self) -> BackendRepo:
        return self.repos.storage_backend_repo

    @property
    def bridge_connection_repo(self) -> BridgeConnectionRepo:
        return self.repos.bridge_connection_repo

    @property
    def connector_repo(self) -> ConnectorRepo:
        return self.repos.connector_repo

    @property
    def skill_package_repo(self) -> SkillPackageRepo:
        return self.repos.skill_package_repo

    @property
    def published_expert_repo(self) -> PublishedExpertRepo:
        return self.repos.published_expert_repo

    @property
    def knowledge_repo(self) -> KnowledgeRepo:
        return self.repos.knowledge_repo

    @property
    def voice_provider_repo(self) -> VoiceProviderRepo:
        return self.repos.voice_provider_repo

    @property
    def care_push_repo(self) -> CarePushRepo:
        return self.repos.care_push_repo

    @property
    def proactive_care_config_repo(self) -> ProactiveCareConfigRepo:
        return self.repos.proactive_care_config_repo

    @property
    def sso_repo(self) -> SsoRepo:
        return self.repos.sso_repo


def build_shared_services(
    *, db: DatabasePool, paths: PathLayout, config: YdszConfig
) -> SharedServices:
    return SharedServices(
        paths=paths,
        config=config,
        repos=RepoBundle.from_pool(db),
    )
