"""Who else could have written a file that this account is about to act on."""

from __future__ import annotations

import os


def private_group(gid: int) -> bool:
    """Whether *gid* is this user's own group with nobody else in it.

    Many Linux systems give every user such a group and make new files writable for it, so refusing
    every group-writable file would refuse the usual case without protecting anything.
    """
    if os.name != "posix":
        return False
    import grp
    import pwd

    try:
        group, user = grp.getgrgid(gid), pwd.getpwuid(os.geteuid())
    except KeyError:
        return False
    if gid != user.pw_gid or group.gr_name != user.pw_name:
        return False
    # Membership is kept in two places: the group's list, and each account's main group.
    return set(group.gr_mem) <= {user.pw_name} and all(
        other.pw_gid != gid or other.pw_uid == user.pw_uid for other in pwd.getpwall()
    )
