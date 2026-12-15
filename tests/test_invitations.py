import pytest

from app.invitations import (
    InvitationError,
    InvitationPermissionDenied,
    hash_invitation_code,
    validate_invitation_request,
)


TENANT = "b0b1c2d3-e4f5-4678-9012-123456789abc"


def test_invitation_code_is_stored_as_one_way_digest():
    code = "A" * 48
    digest = hash_invitation_code(code)
    assert digest != code
    assert len(digest) == 64
    assert digest == hash_invitation_code(code)


def test_short_invitation_code_is_rejected():
    with pytest.raises(InvitationError):
        hash_invitation_code("too-short")


def test_platform_admin_can_issue_tenant_admin_invitation():
    assert validate_invitation_request(
        actor_role="platform_admin",
        target_tenant_id=TENANT,
        requested_role="tenant_admin",
        ttl_hours=72,
    ) == TENANT


@pytest.mark.parametrize("role", ["trader", "viewer"])
def test_tenant_admin_can_only_invite_limited_roles(role):
    assert validate_invitation_request(
        actor_role="tenant_admin",
        target_tenant_id=TENANT,
        requested_role=role,
        ttl_hours=24,
    ) == TENANT


def test_tenant_admin_cannot_escalate_by_inviting_another_admin():
    with pytest.raises(InvitationPermissionDenied):
        validate_invitation_request(
            actor_role="tenant_admin",
            target_tenant_id=TENANT,
            requested_role="tenant_admin",
            ttl_hours=24,
        )


def test_trader_cannot_create_invitations():
    with pytest.raises(InvitationPermissionDenied):
        validate_invitation_request(
            actor_role="trader",
            target_tenant_id=TENANT,
            requested_role="viewer",
            ttl_hours=24,
        )


@pytest.mark.parametrize("ttl", [0, -1, 721])
def test_invitation_expiry_is_bounded(ttl):
    with pytest.raises(InvitationError):
        validate_invitation_request(
            actor_role="platform_admin",
            target_tenant_id=TENANT,
            requested_role="viewer",
            ttl_hours=ttl,
        )


def test_invalid_tenant_id_is_rejected():
    with pytest.raises(InvitationError):
        validate_invitation_request(
            actor_role="platform_admin",
            target_tenant_id="invalid",
            requested_role="viewer",
            ttl_hours=24,
        )


@pytest.mark.parametrize("code", [None, 123, "x" * 257])
def test_invalid_invitation_code_types_and_lengths_are_rejected(code):
    with pytest.raises(InvitationError):
        hash_invitation_code(code)
