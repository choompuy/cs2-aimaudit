"""Static checks: i18n, launcher, theme, colours, imports, layering, module sizes."""

import ast
import re
from pathlib import Path

import pytest

import i18n
import theme
from theme.loader import contrast, font_faces
from tools import sync_theme

ROOT = Path(__file__).resolve().parents[1]
EN, RU = i18n.STR["en"], i18n.STR["ru"]

MODULES = {
    p.relative_to(ROOT).with_suffix("").as_posix().replace("/", ".").removesuffix(".__init__"): p
    for pattern in ("*.py", "core/*.py", "ui/*.py", "theme/*.py", "sources/*.py", "store/*.py", "server/**/*.py", "desktop/*.py")
    for p in ROOT.glob(pattern)
}
SOURCE = {name: p.read_text(encoding="utf-8") for name, p in MODULES.items()}


def package(name: str) -> str:
    return name.split(".")[0]


def joined(*packages: str) -> str:
    return "\n".join(s for name, s in SOURCE.items() if package(name) in packages)


WEB = ROOT / "web" / "src"
WEB_CODE = "\n".join(p.read_text(encoding="utf-8") for p in sorted(WEB.rglob("*")) if p.suffix in (".ts", ".tsx", ".js"))
PY_CODE = joined("core", "sources", "store", "ui", "server", "i18n")

USED_KEYS = set(re.findall(r'(?<![A-Za-z_0-9])t\("([a-z_0-9]+)"', PY_CODE))
USED_KEYS |= set(re.findall(r'(?<![A-Za-z_0-9.])t\("([a-z_0-9]+)"', WEB_CODE))


# -------------------------------------------------------------------- i18n
def test_used_keys_exist():
    assert not USED_KEYS - set(EN)


SAME_IN_RU = {
    "col_adr", "col_hs", "col_kast", "col_mk_multi", "col_u_he", "ut_kind_he", "dash_kast", "dash_rec_adr", "dash_rec_kast",
    "dash_res_u", "dash_sid_label", "faceit_elo", "first_none", "k_BACK",
    "k_FORWARD", "k_LEFT", "k_RIGHT", "kind_faceit", "none_val", "m_k2", "m_k3", "m_k4",
    "open_on_faceit",
    "rr_pt_hp", "rr_pt_money", "rr_u_s", "weapon_none",
    "dc_dyaw", "dc_dpitch", "dc_part_kast", "side_ct", "side_t",
}


def test_ru_is_translated():
    assert not set(RU) - set(EN), "keys unknown to en"
    assert not {k for k in set(EN) - set(RU) if not k.startswith("weapon_")}, "missing in ru"
    assert not {k for k in RU if RU[k] == EN[k]} - SAME_IN_RU, "still English in ru"


def test_web_keys_have_one_fallback():
    """A key used with two different English fallbacks shows two texts for one string."""
    seen: dict[str, set[str]] = {}
    for key, double, single in re.findall(r"""(?<![A-Za-z_0-9.])t\(["']([a-z_0-9]+)["'],\s*(?:"([^"]*)"|'([^']*)')""", WEB_CODE):
        seen.setdefault(key, set()).add((double or single).lower())
    assert not {k: v for k, v in seen.items() if len(v) > 1}


def placeholders(text: str) -> list[str]:
    return sorted(re.findall(r"\{([a-z_0-9]+)[:}]", text))


def test_placeholders_match():
    assert not {k for k in RU if placeholders(RU[k]) != placeholders(EN[k])}


@pytest.mark.parametrize("lang", i18n.LANGS)
def test_formatting(lang):
    t = i18n.make_t(lang)
    t("step_ticks", n=5)
    t("tip_risky", pct=10.0)
    t("tip_err", err=1.0)
    t("tip_lost_first", n=1, m=2)
    t("tip_flashed", n=1, pct=10.0)
    t("tip_slowed", n=1, pct=10.0)
    t("chk_na_ids", n=1, pct=1.0)
    t("chk_angles", med=1.0, n=1)
    t("chk_hitgroups", n=1, vals="x")
    t("err_path_missing", path="x")
    t("chk_sides", n=1, pct=1.0)


def test_navigation_labels():
    nav = re.findall(r"""key: ["'](nav_[a-z_]+)["']""", (WEB / "components" / "AppShell.tsx").read_text(encoding="utf-8"))
    tabs = re.search(r"const tabs = \[([^\]]+)\]", (WEB / "pages" / "match" / "model.ts").read_text(encoding="utf-8"))
    keys = nav + [f"tab_{t}" for t in re.findall(r"""["']([a-z]+)["']""", tabs.group(1))]
    assert nav and tabs and not {k for k in keys if k not in EN or k not in RU}


# ---------------------------------------------------------------- launcher
BAT = (ROOT / "start.bat").read_bytes()


def test_start_bat():
    assert b"streamlit" not in BAT.lower()
    assert b"python -m server --open" in BAT and b"npm run build --prefix web" in BAT
    assert b"\n" not in BAT.replace(b"\r\n", b""), "cmd.exe may mis-parse LF endings"
    assert b"sync_assets.py --if-missing" in BAT
    assert b"py -3" in BAT and b":no_python" in BAT
    assert not (ROOT / "start.sh").exists(), "the project is Windows-only"


def test_start_bat_python_pin():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    major, minor = re.search(r'python-version:\s*"(\d+)\.(\d+)"', ci).groups()
    assert f"== ({major}, {minor})".encode() in BAT and f"py -{major}.{minor}".encode() in BAT


@pytest.mark.parametrize("var", ["TEMP", "TMP", "USERPROFILE", "PIP_CACHE_DIR", "PYTHONPYCACHEPREFIX", "npm_config_cache"])
def test_start_bat_is_portable(var):
    """Deleting the app folder is a complete uninstall."""
    assert f'set "{var}='.encode() in BAT and b"AIMAUDIT_DATA_DIR" in BAT


OUTSIDE = re.compile(
    r"gettempdir|mkdtemp|TemporaryDirectory|NamedTemporaryFile|"
    r"expanduser\(\s*[\"']~|Path\.home|LOCALAPPDATA|APPDATA|USERPROFILE"
)


def test_only_store_picks_folders():
    sources = {n: s for n, s in SOURCE.items() if package(n) != "store"}
    sources |= {p.name: p.read_text(encoding="utf-8") for p in ROOT.glob("tools/*.py")}
    assert not [
        f"{name}: {line.strip()}"
        for name, text in sources.items()
        for line in text.splitlines()
        if not line.lstrip().startswith("#") and OUTSIDE.search(line)
    ]


# ------------------------------------------------------------------- theme
def test_web_tokens_match_tokens():
    values = theme.tokens(sync_theme.WEB_THEME)
    assert (WEB / "styles" / "tokens.css").read_text(encoding="utf-8") == sync_theme.web_tokens_css(values), "run python tools/sync_theme.py"
    assert (WEB / "lib" / "tokens.ts").read_text(encoding="utf-8") == sync_theme.web_tokens_ts(values), "run python tools/sync_theme.py"
    assert all((ROOT / f["file"]).is_file() for f in font_faces() if f.get("file"))


def test_no_streamlit_left():
    assert "streamlit" not in (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert not {n for n, s in SOURCE.items() if re.search(r"^\s*(import|from) (streamlit|plotly)\b", s, re.M)}
    assert not (ROOT / ".streamlit").exists() and not (ROOT / "views").exists()


@pytest.mark.parametrize("name", [n for n in SOURCE if package(n) in ("ui", "server", "i18n")])
def test_no_colour_literals(name):
    assert not re.findall(r"#[0-9a-fA-F]{6,8}\b|\brgba?\(", SOURCE[name]), "use theme.tok()"


@pytest.mark.parametrize("fg, bg", [
    ("text-primary", "bg-app"), ("text-primary", "surface-3"), ("text-secondary", "bg-app"),
    ("text-secondary", "surface-2"), ("text-inverse", "accent"),
])
@pytest.mark.parametrize("theme_name", theme.available_themes())
def test_aa_contrast(theme_name, fg, bg):
    tokens = theme.tokens(theme_name)
    assert contrast(tokens[fg], tokens[bg]) >= 4.5


# ------------------------------------------------------------ architecture
IMPORTS: dict[str, set[str]] = {}
for _name, _text in SOURCE.items():
    IMPORTS[_name] = set()
    for _node in ast.walk(ast.parse(_text)):
        if isinstance(_node, ast.Import):
            IMPORTS[_name] |= {a.name for a in _node.names}
        elif isinstance(_node, ast.ImportFrom) and _node.module and _node.level == 0:
            IMPORTS[_name].add(_node.module)


def local_imports(name: str) -> set[str]:
    out = set()
    for target in IMPORTS[name]:
        while target and target not in MODULES:
            target = target.rpartition(".")[0]
        out.add(target)
    return out - {"", name}


def test_no_import_cycles():
    done: set[str] = set()

    def visit(name: str, path: list[str]):
        assert name not in path, " -> ".join([*path, name])
        if name not in done:
            for target in sorted(local_imports(name)):
                visit(target, [*path, name])
            done.add(name)

    for name in sorted(MODULES):
        visit(name, [])


def test_graphite_palette_and_metric_semantics():
    tokens = theme.tokens()
    assert tokens["bg-app"] == "#0B0D10"
    assert tokens["surface-1"] == "#13161A"
    assert tokens["primary"] == "#C8F04A"
    assert tokens["secondary"] == "#5AA9E6"
    assert tokens["tertiary"] == "#A98AE6"
    assert tokens["quaternary"] == "#E8A33D"
    assert tokens["positive"] == "#3FCF8E"
    assert tokens["negative"] == "#F2555A"
    assert tokens["surface-hover"] == "#1b1e22"
    assert tokens["border-subtle"].endswith(",0.070)")
    assert tokens["border-strong"].endswith(",0.130)")
    assert tokens["chart-grid"].endswith(",0.060)")


def test_insight_templates_receive_numeric_values_for_numeric_formats():
    t = i18n.make_t("en")
    t("dins_bias", val=1.25, dir="left", n=20)
    t("dins_spray_heads", hs=50.0, fa=20.0, err=4.5, n=30)
    t("dins_stop_cost", swr=60.0, mwr=45.0, pp=15.0, n=40)
    t("dins_open_side", hi_side="CT", hi=60.0, lo_side="T", lo=40.0, d=20.0)
    t("dins_unused", v=250.0, n=20)
    t("dins_alone", zone=35.0, n=20)


@pytest.mark.parametrize("leaf", ["core", "ui", "theme", "sources", "store"])
def test_layering(leaf):
    """Analysis and presentation helpers never reach up into the API layer."""
    banned = {"server", "desktop", "fastapi", "uvicorn"}
    assert not {
        (name, target)
        for name in MODULES if package(name) == leaf
        for target in IMPORTS[name] if package(target) in banned
    }


def test_module_size():
    assert not {n: len(s.splitlines()) for n, s in SOURCE.items() if len(s.splitlines()) > 1500}


_PX_KEPT = re.compile(r"^(border(?!-radius)|outline|box-shadow|text-shadow|filter|backdrop-filter|stroke)")


def test_css_sizes_come_from_rem_and_tokens():
    """Sizes follow the browser's font size: rem and the --space / --font-size /
    --radius tokens. px stays only for hairlines (<= 1px), borders, shadows and
    strokes; media queries are in em."""
    found = []
    for path in sorted((WEB / "src").rglob("*.css")):
        if path.name == "tokens.css":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            declaration = re.match(r"\s*([a-z-]+):\s*(.+);", line)
            if declaration and not _PX_KEPT.match(declaration[1]):
                if any(abs(float(px)) > 1 for px in re.findall(r"(?<![\w.])(-?[\d.]+)px", declaration[2])):
                    found.append(f"{path.name}:{number}: {line.strip()}")
            if re.match(r"\s*@(media|container)", line) and "px" in line:
                found.append(f"{path.name}:{number}: {line.strip()}")
    assert not found, "use rem / tokens instead of px:\n" + "\n".join(found)


def test_css_font_sizes_use_the_type_scale():
    allowed = re.compile(r"^(inherit|var\(--(font-size-(xs|md|lg|xl|2xl)|label|rr-sm|rr-md)\)|clamp\(var\(--font-size-\w+\), [\d.]+vw, var\(--font-size-\w+\)\))$")
    found = []
    for path in sorted((WEB / "src").rglob("*.css")):
        if path.name == "tokens.css":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            declaration = re.match(r"\s*font-size:\s*(.+);", line)
            if declaration and not allowed.match(declaration[1]):
                found.append(f"{path.name}:{number}: {line.strip()}")
    assert not found, "font sizes come from --font-size-xs/md/lg/xl/2xl:\n" + "\n".join(found)
