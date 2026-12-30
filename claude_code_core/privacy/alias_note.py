"""What the model is told about the aliases it sees."""

__all__ = ["ALIAS_NOTE"]

#: Tells the model how to read the aliases. Written without a number, because text
#: that looks like an alias is given one itself.
ALIAS_NOTE = (
    "Names in this conversation are replaced by aliases before you see them: person-N, org-N, "
    "host-N, project-N, term-N, example-N.invalid, person-N@example.invalid. Use them exactly as "
    "written. The user sees the real names, so do not write about the aliases. "
    "Two person aliases next to each other are a family name and a given name. "
    "person-N-altM is another spelling of the same family name as person-N, for example in a "
    "login or a mail address (person-N-altM@example.invalid). A reader of the real names would "
    "see that they match, so treat such a login or address as belonging to that person, and say "
    "so in a few words when only the matching name supports it. When several people share the "
    "name, ask which one is meant."
)
