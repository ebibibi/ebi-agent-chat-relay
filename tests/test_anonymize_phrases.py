"""Names inside phrases: only the name is hidden, all of it, and the reader can follow."""

from __future__ import annotations

import itertools
import re
from pathlib import Path

import pytest

from claude_code_core.privacy.japanese import names_in
from claude_code_core.privacy.spelling import account_key, reduced
from claude_code_core.privacy.terms import refine, refine_all
from tests.anonymize_rigs import ListDetector, make_conversation

MEMO = """# 桜庭ロジスティクス様 ファイルサーバー移行 定例
出席: 諸星 あかり（情シス課長）、ふじいさん、当社 羽村
- 新基盤「ミナヅキ」は1月中旬に切り替え。桜庭ロジ側の承認者は諸星さん
- 旧サーバー sbrfile03 は容量不足。移行先は SBR-AZFS-01
- 連絡先: a.morohoshi@sakuraba-logi.example / 03-5550-0142
"""
OWNER = "gateway: 10.77.8.254\nowner: 諸星あかり\n"
ORDER = "桜庭ロジ向けの報告書 report.md を書いて。議事メモ.md も読んで。"
QUESTION = "諸星さんのメールアドレスと、ミナヅキの移行先サーバー名は？ ふじいさん の権限も。"
#: What the real detector reported for these texts: too much, and of the wrong kind.
REPORTED = {
    "桜庭ロジ向けの報告書": "org",
    "議事メモ": "domain",
    "諸星あかり": "org",
    "10.77.8.254": "term",
    "sbrfile03": "person",
    "SBR-AZFS-01": "person",
    "諸星 あかり": "person",
    "ふじいさん": "person",
    "ふじ": "person",
    "庭ロジ": "org",
    "桜庭ロジスティクス様": "org",
    "桜庭ロジ側の承認者は諸星さん": "org",
    "ミナヅキ": "project",
    "羽村": "person",
    "情シス課長": "org",
    "諸星さんのメールアドレス": "person",
}
SECRETS = [
    *("桜庭", "諸星", "あかり", "ふじい", "羽村", "ミナヅキ", "sbrfile03", "SBR-AZFS-01"),
    *("morohoshi", "sakuraba", "5550-0142", "10.77.8.254"),
]


async def sent(*texts: str, reported: dict[str, str] | None = None, read_as=None):
    detector = ListDetector(REPORTED if reported is None else reported)
    detector.read_as = {"諸星": "モロボシ"} if read_as is None else read_as
    conversation = make_conversation(detector)
    out = []
    for text in texts:
        await conversation.inspect([text])
        out.append(conversation.render(text))
        assert conversation.names.restore(out[-1]) == text
    return conversation.names, out


async def test_a_question_uses_the_aliases_of_the_text_it_is_about():
    names, (order, owner, memo, question) = await sent(ORDER, OWNER, MEMO, QUESTION)
    for text, secret in itertools.product((order, owner, memo, question), SECRETS):
        assert secret not in text

    asked = re.fullmatch(
        r"(person-[\w-]+)さんのメールアドレスと、(project-\d+)の移行先サーバー名は？ "
        r"(person-[\w-]+)さん の権限も。",
        question,
    )
    assert asked, question
    person, project, other = asked.groups()
    assert re.search(rf"出席: {person} person-\d+（情シス課長）、{other}さん、当社 person-", memo)
    assert f"承認者は{person}さん" in memo
    assert f"「{project}」" in memo
    # Machines look like machines, addresses like addresses.
    assert re.search(r"旧サーバー host-\d+ は容量不足。移行先は host-\d+\n", memo)
    assert re.search(r"連絡先: person-\d+(?:-alt\d+)?@example\.invalid / term-\d+", memo)
    assert "gateway: 203.0.113.1\n" in owner
    # The answer comes back with the real names.
    host = re.search(r"移行先は (host-\d+)", memo)[1]
    mail = re.search(r"person-\d+(?:-alt\d+)?@example\.invalid", memo)[0]
    # It shows whose address it is, as ``morohoshi`` does to a reader of the original.
    assert mail.partition("-alt")[0].partition("@")[0] == person.partition("-alt")[0]
    assert names.restore(f"{mail} / {host}") == "a.morohoshi@sakuraba-logi.example / SBR-AZFS-01"


async def test_ordinary_words_and_file_endings_stay_readable():
    _, (order,) = await sent(ORDER)
    assert re.fullmatch(r"org-\d+向けの報告書 report\.md を書いて。議事メモ\.md も読んで。", order)


async def test_a_family_name_is_the_same_alias_in_every_full_name():
    text = "営業の千鳥 まりなさんと経理の千鳥 蒼太さんは別の人。千鳥さんと千鳥蒼太です。"
    # The second given name was not reported at all.
    reported = {"千鳥 まりな": "person", "千鳥蒼太": "person"}
    _, (out,) = await sent(text, reported=reported)
    match = re.fullmatch(
        r"営業の(\S+) (\S+)さんと経理の(\S+) (\S+)さんは別の人。"
        r"(\S+)さんと(person-\d+)(person-\d+)です。",
        out,
    )
    assert match, out
    family, first, family2, second, family3, family4, second2 = match.groups()
    assert family == family2 == family3 == family4
    assert second == second2
    # Two people of one family are not made one.
    assert first != second


async def test_a_full_name_written_together_is_recognised_once_its_halves_are():
    _, (first, _, again) = await sent("owner: 諸星あかり", "諸星 あかり", "owner: 諸星あかり\n")
    assert re.fullmatch(r"owner: org-\d+", first)
    assert re.fullmatch(r"owner: person-\d+person-\d+\n", again)


async def test_an_address_has_the_number_of_its_account_and_of_nobody_else():
    text = "k.yaezu@tokiwa.example it@tokiwa.example / 八重洲さん 汐留さん"
    names, (out,) = await sent(text, reported={"八重洲": "person", "汐留": "person"})
    mail, other, one, two = re.findall(r"person-\d+", out)
    assert names.restore(mail) == "k.yaezu"
    assert len({mail, other, one, two}) == 4
    assert names.restore(other) == other


@pytest.mark.parametrize("kind", ["person", "org", "project", "term"])
@pytest.mark.parametrize("name", ["sbrfile03", "SBR-AZFS-01", "TYOSQL11"])
def test_a_server_is_a_host_whatever_the_detector_called_it(name, kind):
    assert [t.category for t in refine(name, kind, f"旧サーバー{name}から")] == ["host"]


def test_the_host_report_wins_for_a_name_with_a_number():
    found = [("KSF-LT-2291", "person"), ("KSF-LT-2291", "host")]
    assert [t.category for t in refine_all(found, "KSF-LT-2291")] == ["host"]


NAMES = [
    *(
        "諸星",
        "諸星 あかり",
        "ふじい",
        "はやみ",
        "やまと",
        "はると",
        "氏家",
        "君島",
        "殿村",
        "部谷",
    ),
    *(
        "桜庭ロジ",
        "丸の内テクノ",
        "虎ノ門商会",
        "ほしのや",
        "みなと湯",
        "有明とうふ店",
        "鬼ヶ島物産",
    ),
    *(
        "ミナヅキ",
        "Nightjar",
        "SBR商会",
        "のはら園",
        "かもめ",
        "とまり木",
        "もとやま",
        "側島",
        "代々木製作所",
    ),
]
AROUND = [
    *(
        "{}",
        "{}さん",
        "{}様",
        "{}の",
        "{}さんのメールアドレス",
        "{}様の基幹システム",
        "{}向けの報告書",
    ),
    *(
        "{}側の承認者",
        "{}の担当者は",
        "担当者は{}さん",
        "弊社の担当は{}",
        "{}さんから電話がありました",
    ),
    *("{}さんのフォルダにあります", "{}の権限を確認して", "{}報告書", "{}課長", "{}さん宛の見積書"),
    *("{}より連絡", "{}との打ち合わせ", "{}について相談", "当社 {}", "{}の移行先サーバー名"),
]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("phrase", AROUND)
def test_no_part_of_a_name_is_cut_off_with_the_words_around_it(phrase, name):
    text = phrase.format(name)
    assert any(name in part for part in names_in(text)), names_in(text)
    values = [t.value for t in refine(text, "org", text)]
    left = text
    for value in sorted(values, key=len, reverse=True):
        left = left.replace(value, "\0")
    assert left == phrase.format("\0") or name in values or name not in left, values
    assert not any(c in left for c in set(name) - set(phrase) - {" "}), (left, values)


@pytest.mark.parametrize("phrase", AROUND)
def test_what_surrounds_a_name_is_not_part_of_the_entry(phrase):
    text = phrase.format("諸星")
    assert [t.value for t in refine(text, "person", text)] == ["諸星"]


async def test_two_names_in_one_report_are_two_entries():
    text = "暁星印刷の担当は冬木さん。冬木さんは暁星印刷にいます。"
    _, (out,) = await sent(text, reported={"暁星印刷の担当は冬木さん": "org"})
    assert out == "org-001の担当はperson-001さん。person-001さんはorg-001にいます。"


@pytest.mark.parametrize("name", ["鷺沢", "はなぶさ", "早﨑"])
async def test_a_phrase_reuses_the_known_name_even_when_reported_as_an_org(name: str) -> None:
    detector = ListDetector({name: "person"})
    conversation = make_conversation(detector)
    await conversation.inspect([name])
    alias = conversation.render(name)

    # The detector now reports only the longer span, without the title.
    phrase = f"決裁は{name}"
    detector.names = {phrase: "org"}
    text = f"{phrase}さん"
    await conversation.inspect([text])
    rendered = conversation.render(text)
    assert rendered == f"決裁は{alias}さん"
    assert conversation.names.restore(rendered) == text
    assert conversation.names.version == 1


@pytest.mark.parametrize("phrase", ["決裁はすみ", "決裁は椿原", "椿原のすみ"])
async def test_an_uncertain_name_boundary_keeps_the_whole_finding(phrase: str) -> None:
    # Both はすみ and すみ are names. An unknown suffix or prefix is no basis for a cut either.
    _, (_, out) = await sent(
        "はすみ、すみ", phrase, reported={"はすみ": "person", "すみ": "person", phrase: "org"}
    )
    assert re.fullmatch(r"org-\d+", out)


async def test_a_quoted_name_is_whole_even_if_it_ends_in_a_known_name() -> None:
    _, (_, out) = await sent(
        "鷺沢", "「決裁は鷺沢」", reported={"鷺沢": "person", "決裁は鷺沢": "org"}
    )
    assert out == "「org-001」"


async def test_a_quoted_name_is_kept_whole():
    text = "店の名前は「まちの電話」です。"
    _, (out,) = await sent(text, reported={"まちの電話": "org"})
    assert out == "店の名前は「org-001」です。"


async def test_columns_are_not_one_name():
    text = "morohoshi sbrfile03 keiri$"
    _, (out,) = await sent(text, reported={text: "term"})
    assert re.fullmatch(r"\S+-\d+ host-\d+ term-\d+", out)


@pytest.mark.parametrize(
    ("kana", "latin"),
    [
        *(
            ("モロボシ", "morohoshi"),
            ("フジイ", "fujii"),
            ("オオトリ", "ohtori"),
            ("サトウ", "satoh"),
        ),
        *(("ショウジ", "shoji"), ("ナンブ", "nambu"), ("ハットリ", "hattori"), ("ホッタ", "hotta")),
        *(("ふじい", "FUJII"), ("チバ", "chiba"), ("キリュウ", "kiryu"), ("イノウエ", "inoue")),
    ],
)
def test_a_reading_and_its_romanisations_are_equal(kana, latin):
    assert reduced(kana) == reduced(latin) != ""


@pytest.mark.parametrize(
    ("kana", "latin"), [("カトウ", "goto"), ("フジイ", "fuji"), ("モリ", "mori1x")]
)
def test_different_names_are_not_equal(kana, latin):
    assert reduced(kana) != reduced(latin)


def test_the_family_name_of_a_login():
    keys = [account_key(v) for v in ("k-fujii", "fujii.k", "kenta.fujii", "adm-k-fujii")]
    assert keys == [(reduced("fujii"), "k")] * 4
    assert account_key("fujii01") == (reduced("fujii"), "")
    assert account_key("a-b-c-d") is None


async def base_of(text: str, reported: dict[str, str], **read_as: str) -> list[str]:
    _, (out,) = await sent(text, reported=reported, read_as=read_as)
    return [a.partition("-alt")[0] for a in re.findall(r"person-\d+(?:-alt\d+)?", out)]


async def test_a_login_shows_whose_family_name_it_has_in_either_order():
    for text in ("ふじいさん k-fujii", "k-fujii ふじいさん", "k-fujii / k.fujii / ふじい"):
        names = {"ふじい": "person", "k-fujii": "person", "k.fujii": "person"}
        assert len(set(await base_of(text, names))) == 1, text


async def test_people_who_only_share_a_family_name_are_not_merged():
    logins = {"a-sato": "person", "k-sato": "person", "佐藤": "person"}
    a, k, name = await base_of("a-sato k-sato 佐藤", logins, 佐藤="サトウ")
    assert len({a, k, name}) == 3
    # Known first, the name goes with the first login; the second is somebody else.
    name, a, k = await base_of("佐藤 a-sato k-sato", logins, 佐藤="サトウ")
    assert a != k
    # Read alike, written differently: two families.
    both = {"斎藤": "person", "斉藤": "person", "saito": "person"}
    assert len(set(await base_of("斎藤 斉藤 saito", both, 斎藤="サイトウ", 斉藤="サイトウ"))) >= 2


async def test_names_of_systems_are_found_by_the_words_before_them():
    text = (
        "新基盤「ミナヅキ」と基幹システム「こもれび」、店名は「まちの電話」。設定「保存」を押す。"
    )
    _, (out,) = await sent(text, reported={})
    assert re.fullmatch(
        r"新基盤「project-\d+」と基幹システム「project-\d+」、店名は「org-\d+」。設定「保存」を押す。",
        out,
    )


async def test_a_piece_of_an_ordinary_word_is_not_a_name():
    _, (out,) = await sent("情シスに連絡", reported={"シス": "org"})
    assert out == "情シスに連絡"


@pytest.mark.parametrize("separate", [False, True])
@pytest.mark.parametrize("detected", [False, True])
async def test_spacing_keeps_one_alias_number_for_an_unsplit_name(
    separate: bool, detected: bool
) -> None:
    compact = "諸星あかり"
    forms = [compact, "諸星 あかり", "諸星　あかり"]
    reported = {name: "person" for name in (forms if detected else [compact])}
    texts = forms if separate else ["、".join(forms)]
    _, out = await sent(*texts, reported=reported)
    rendered = "、".join(out).split("、")
    assert re.fullmatch(r"person-\d+", rendered[0])
    for alias in rendered[1:]:
        assert re.fullmatch(rf"{rendered[0]}-alt\d+", alias)


async def test_full_width_name_with_surrounding_punctuation() -> None:
    text = "（林　太郎）"
    _, (out,) = await sent(text, reported={text: "person"})
    assert re.fullmatch(r"（person-\d+）", out)


@pytest.mark.parametrize("name", ["林　太郎", "佐藤　翔", "林　翔"])
async def test_full_width_space_keeps_a_single_character_in_the_name(name: str) -> None:
    _, (out,) = await sent(f"{name}です。林の中", reported={name: "person"})
    assert re.fullmatch(r"person-\d+です。林の中", out)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("担当者は林　太郎", r"担当者はperson-\d+"),
        ("担当：林　太郎", r"担当：person-\d+"),
        ("担当　林　太郎", r"担当　person-\d+"),
        ("林　太郎のメールアドレス", r"person-\d+のメールアドレス"),
        ("「林　太郎」", r"「person-\d+」"),
        ("林　太郎　様", r"person-\d+　様"),
        ("林　太郎、佐藤　翔", r"person-\d+、person-\d+"),
        ("山﨑　翔", r"person-\d+"),
        ("𠮷田　翔", r"person-\d+"),
    ],
)
async def test_full_width_name_is_hidden_when_more_than_the_name_is_reported(
    text: str, expected: str
) -> None:
    names, (out,) = await sent(text, reported={text: "person"})
    assert re.fullmatch(expected, out)
    assert names.restore(out) == text


@pytest.mark.parametrize(
    ("row", "category"),
    [("諸星　羽村　桜庭", "person"), ("桜庭　羽村", "org"), ("諸星　　羽村", "person")],
)
def test_full_width_column_separators_still_split_entries(row: str, category: str) -> None:
    assert [term.value for term in refine(row, category, row)] == row.split()


@pytest.mark.parametrize("space", [" ", "　"])
async def test_spacing_preserves_known_family_and_given_aliases(space: str) -> None:
    spaced = f"諸星{space}あかり"
    _, (first, second, third) = await sent(
        spaced, "諸星あかり", "諸星さん", reported={spaced: "person", "諸星あかり": "person"}
    )
    family, given = first.split(space)
    assert second == family + given
    assert third == family + "さん"


async def test_spacing_survives_a_reload(tmp_path: Path) -> None:
    detector = ListDetector({"諸星あかり": "person", "諸星 あかり": "person"})
    conversation = make_conversation(detector, tmp_path)
    await conversation.inspect(["諸星あかり"])
    alias = conversation.render("諸星あかり")
    await conversation.inspect(["諸星 あかり"])
    spaced = conversation.render("諸星 あかり")

    resumed = make_conversation(detector, tmp_path)
    text = "諸星あかり、諸星 あかり、諸星　あかり"
    await resumed.inspect([text])
    rendered = resumed.render(text)
    assert rendered == f"{alias}、{spaced}、{alias}-alt3"
    assert resumed.names.restore(rendered) == text


@pytest.mark.parametrize("sent_before", [False, True])
async def test_a_family_name_on_its_own_is_still_recognised_in_both_spellings(
    sent_before: bool,
) -> None:
    names = ["諸星あかり", "諸星 あかり", "諸星 健太"]
    text = "諸星あかり、諸星 あかり、諸星 健太、諸星さん"
    earlier = names[:2] if sent_before else []
    conversation = make_conversation(ListDetector(dict.fromkeys(names, "person")))
    out = []
    for message in [*earlier, text]:
        await conversation.inspect([message])
        out.append(conversation.render(message))
    compact, spaced, other, alone = out[-1].split("、")
    family, given = spaced.split(" ")
    assert compact == family + given
    assert other.split(" ")[0] == family
    assert alone == family + "さん"
    assert conversation.names.restore(out[-1]) == text
    # What was sent before is still written the way it was sent, with one number.
    assert all(re.fullmatch(r"person-001(-alt2)?", alias) for alias in out[:-1])
    assert [conversation.render(name) for name in earlier] == out[:-1]
