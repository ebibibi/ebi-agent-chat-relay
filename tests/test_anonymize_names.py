"""Terms, chunks and the alias table: what is hidden, and that it always comes back."""

from __future__ import annotations

import json
import random
import stat
import subprocess
import sys

import pytest

from claude_code_core.privacy.chunks import MAX_CHARS, chunks
from claude_code_core.privacy.names import NameTable
from claude_code_core.privacy.rules import AnonymizationRules
from claude_code_core.privacy.terms import Term, known_shapes, refine


def table(rules: dict | None = None, path=None) -> NameTable:
    return NameTable(AnonymizationRules.from_dict(rules or {"builtins": []}), path)


def hidden(value: str, category: str, context: str) -> list[str]:
    return [t.value for t in refine(value, category, context)]


@pytest.mark.parametrize(
    "value",
    [
        "Azure",
        "GitHub Actions",
        "Contents of",
        "担当者",
        "0x80070005",
        "report.md",
        "12-27",
        "03T09",
        "drwxr-xr-x",
        "$HOME",
        "--verbose",
    ],
)
def test_public_names_and_plain_values_are_left_alone(value):
    assert hidden(value, "org", f"see {value} here") == []


def test_a_company_has_one_alias_with_and_without_its_legal_form():
    text = "霜月建設株式会社の件。霜月建設は来週です。"
    names = table()
    names.learn(refine("霜月建設株式会社", "org", text))
    assert names.render(text) == "org-001株式会社の件。org-001は来週です。"


def test_each_half_of_a_full_name_is_hidden():
    assert hidden("Haruto Nishikigi", "person", "Haruto Nishikigi wrote") == [
        "Haruto Nishikigi",
        "Haruto",
        "Nishikigi",
    ]


def test_a_fragment_is_extended_to_the_word_it_was_cut_from():
    assert hidden("uto Nishikig", "person", "Author: Haruto Nishikigi")[0] == "Haruto Nishikigi"


def test_a_one_character_family_name_is_hidden_with_its_title():
    text = "窓口は林さん。森林は別の話。"
    assert hidden("林", "person", text) == ["林さん"]


def test_fixed_shapes_are_found_without_a_detector():
    text = (
        r"\\TKBFS01\share C:\Users\k-usami\x /home/m.ootori/y 10.20.30.40 127.0.0.1 "
        "a.sato@amagiri-sys.example contoso-jp.onmicrosoft.com dc01.ad.tachibana.local "
        "kvyukishiro.vault.azure.net 03-1234-5678"
    )
    values = {t.value for t in known_shapes(text)}
    assert {
        "TKBFS01",
        "k-usami",
        "m.ootori",
        "10.20.30.40",
        "a.sato@amagiri-sys.example",
        "amagiri-sys",
        "contoso-jp",
        "dc01.ad.tachibana.local",
        "kvyukishiro",
        "03-1234-5678",
    } <= values
    assert "127.0.0.1" not in values


NAMES = {
    "Nightjar": "project",
    "nightjar": "project",
    "鳴瀬水産": "org",
    "Pham": "person",
    "CORP\\j.doe": "person",
    '"quoted"': "term",
    "10.1.2.3": "ipv4",
}


def test_what_is_replaced_comes_back_exactly():
    names = table()
    names.learn(Term(v, c) for v, c in NAMES.items())
    alphabet = [
        *NAMES,
        *("org-001", "person-002@example.invalid", "203.0.113.1", "example-001.invalid", "host-0"),
        *(" ", "7", "a", "-", ".", "_", "さん", "\n", "NIGHTJAR", "nightjarX", "%E9%B3%B4"),
    ]
    rng = random.Random(2592)
    for _ in range(3000):
        text = "".join(rng.choices(alphabet, k=rng.randint(1, 9)))
        names.scan([text])
        sent = names.render(text)
        assert names.restore(sent) == text, text
        for name in ("Nightjar", "NIGHTJAR", "鳴瀬水産"):
            assert name not in sent, text


def test_restoring_inside_json_keeps_it_valid():
    names = table()
    names.learn(Term(v, c) for v, c in NAMES.items())
    value = {"cmd": 'net user CORP\\j.doe "quoted"'}
    names.scan([value["cmd"]])
    sent = json.dumps({"cmd": names.render(value["cmd"])})
    assert "j.doe" not in sent
    assert json.loads(names.restore_in_json(sent)) == value


def test_short_names_are_not_replaced_inside_words():
    names = table()
    names.learn([Term("ana", "person")])
    assert names.render("banana ana") == "banana person-001"


def test_encoded_forms_of_a_known_name_are_hidden():
    names = table()
    names.learn([Term("鳴瀬水産", "org")])
    text = r"{\"c\": \"\u9cf4\u702c\u6c34\u7523\"} /q=%E9%B3%B4%E7%80%AC%E6%B0%B4%E7%94%A3"
    names.scan([text])
    sent = names.render(text)
    assert "u9cf4" not in sent and "%E9" not in sent
    assert names.restore(sent) == text


def test_rendering_at_an_earlier_version_ignores_later_names():
    names = table()
    names.learn([Term("Nightjar", "project")])
    before = names.version
    names.learn([Term("Thornbury", "org")])
    assert "Thornbury" in names.render("Nightjar Thornbury", before)
    assert names.leftovers("Nightjar Thornbury", before) == 1


def test_the_table_survives_a_restart_and_is_private(tmp_path):
    path = tmp_path / "names.json"
    first = table(path=path)
    first.learn([Term("Nightjar", "project"), Term("NIGHTJAR", "project")])
    again = table(path=path)
    assert again.version == first.version == 2
    assert again.render("Nightjar NIGHTJAR") == first.render("Nightjar NIGHTJAR")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_a_dictionary_term_is_replaced_even_if_it_is_a_public_word():
    names = table({"terms": [{"value": "Horizon", "category": "org"}], "builtins": []})
    names.scan(["the Horizon tenant"])
    assert names.render("the Horizon tenant") == "the org-001 tenant"


def test_chunks_cover_the_text_and_an_insertion_keeps_most_of_them():
    rng = random.Random(1)
    lines = [f"line {i} " + "x" * rng.randint(0, 120) for i in range(400)]
    text = "\n".join(lines)
    before = [c.text for c in chunks(text)]
    for line in lines:
        assert any(line in c for c in before)
    after = {c.text for c in chunks("\n".join([*lines[:50], "inserted", *lines[50:]]))}
    assert sum(c not in after for c in before) <= 4


def test_a_name_across_a_cut_is_whole_in_one_chunk():
    for offset in range(MAX_CHARS - 20, MAX_CHARS + 5):
        text = "x" * offset + " 鳴瀬水産ホールディングス " + "y" * 900
        assert any("鳴瀬水産ホールディングス" in c.text for c in chunks(text)), offset


def test_a_short_dictionary_term_inside_a_word_is_hidden_with_the_word():
    names = table({"terms": [{"value": "QZX", "category": "org"}], "builtins": []})
    text = "QZX QZXServer01 and myQZX"
    names.scan([text])
    sent = names.render(text)
    assert "QZX" not in sent
    assert names.restore(sent) == text


@pytest.mark.parametrize("name", ["hkdjump01", "tk-web-02", "SalesDC1201", "OSKSQL03", "nwfw-01"])
def test_host_names_built_from_a_role_and_a_number_are_found_by_form(name):
    assert name in {t.value for t in known_shapes(f"retry on {name}: failed")}


@pytest.mark.parametrize(
    "word", ["sha256", "base64", "utf-16", "es2022", "int32", "python312", "x509"]
)
def test_ordinary_words_with_numbers_are_not_host_names(word):
    assert not list(known_shapes(f"uses {word} here"))


def test_a_particle_is_not_part_of_the_name():
    assert hidden("鳴瀬水産の", "org", "鳴瀬水産の件") == ["鳴瀬水産"]


@pytest.mark.parametrize(
    "span",
    [
        "drwxr-xr-x 3 k-takase staff 4096 Dec 27 12:35",
        "2026-12-03T09:12:44Z k-takase",
        "@k-takase",
        "- k-takase",
        "xr-x 3 k-takase",
    ],
)
def test_what_surrounds_a_name_does_not_hide_it_from_the_table(span):
    names = table()
    names.learn(refine(span, "person", f"x {span} y"))
    assert "takase" not in names.render(f"x {span} y")


LEARNER = """
import sys
from pathlib import Path
from claude_code_core.privacy.names import NameTable
from claude_code_core.privacy.rules import AnonymizationRules
from claude_code_core.privacy.terms import Term
names = NameTable(AnonymizationRules.from_dict({"builtins": []}), Path(sys.argv[1]))
print("ready", flush=True)
sys.stdin.readline()
own = [f"{sys.argv[2]}name{i}x" for i in range(25)]
for value in own:
    names.learn([Term("Nightjar", "org"), Term(value, "org")])
print(names.render("Nightjar " + " ".join(own)))
"""


def test_processes_that_share_a_namespace_share_one_table(tmp_path):
    path = tmp_path / "names.json"
    running = [
        subprocess.Popen(
            [sys.executable, "-c", LEARNER, str(path), who],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        for who in "abc"
    ]
    for process in running:
        assert process.stdout.readline() == "ready\n"
    for process in running:
        process.stdin.write("go\n")
        process.stdin.flush()
    names = table(path=path)
    aliases = []
    for who, process in zip("abc", running, strict=True):
        sent, _ = process.communicate(timeout=30)
        assert process.returncode == 0
        names.refresh()
        assert names.restore(sent).split() == ["Nightjar", *(f"{who}name{i}x" for i in range(25))]
        aliases += sent.split()
    assert names.version == len(set(aliases)) == 76
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_a_table_that_was_open_learns_what_another_one_added(tmp_path):
    path = tmp_path / "names.json"
    first, second = table(path=path), table(path=path)
    first.learn([Term("Nightjar", "project")])
    second.learn([Term("Thornbury", "project"), Term("Nightjar", "project")])
    first.refresh()
    text = "Nightjar Thornbury"
    assert first.version == second.version == 2
    assert first.render(text) == second.render(text) == "project-001 project-002"
