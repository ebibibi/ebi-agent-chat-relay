"""An operator's own commands, run on time by the relay (ADR-0061).

``definitions`` reads the private ``*.toml`` files, ``timing`` says when a schedule is due,
``store`` keeps state and results, ``process`` runs one command, ``engine`` ties them together and
``host`` decides which process does it. Nothing in here accepts a command from a request.
"""
