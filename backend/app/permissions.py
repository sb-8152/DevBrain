"""Role and space boundaries enforced by the API and the stage engine."""
from __future__ import annotations

from .enums import STAGE_OWNER_SPACE, Role, SpaceKind, Stage
from .models import User


def is_rd(user: User) -> bool:
    return user.space.kind == SpaceKind.RD.value


def is_delivery(user: User) -> bool:
    return user.space.kind == SpaceKind.DELIVERY.value


def can_view_stage(user: User, stage: Stage) -> bool:
    if is_rd(user):
        return True
    return STAGE_OWNER_SPACE[stage] == SpaceKind.DELIVERY


def can_run_stage(user: User, stage: Stage) -> bool:
    return user.space.kind == STAGE_OWNER_SPACE[stage].value


def can_view_product_tree(user: User) -> bool:
    return is_rd(user)


def can_view_knowledge(user: User) -> bool:
    return is_rd(user)


def can_manage_settings(user: User) -> bool:
    return is_rd(user)


def can_create_feature(user: User) -> bool:
    return user.role == Role.DELIVERY.value


def can_create_brain(user: User) -> bool:
    return is_rd(user)
