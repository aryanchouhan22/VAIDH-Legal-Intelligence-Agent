"""Matter + visibility checks. Deny by default."""
ALL = {"matter_shared", "team_internal", "lawyer_private"}
TEAM = {"matter_shared", "team_internal"}
# Taken from the assignment table. TODO: load from story/characters.json.
ACTORS = {
    "nisha": ("A", ALL), "kavya": ("A", ALL), "arjun": ("A", TEAM),
    "dev": ("A", TEAM), "meera": ("A", {"matter_shared"}), "farah": ("B", ALL),
}
APPROVERS = {"nisha"}
EXECUTORS = {"nisha", "dev"}


def can_read(actor, matter, visibility):
    scope = ACTORS.get(actor)
    return bool(scope) and scope[0] == matter and visibility in scope[1]
