"""The app and the speech service are two things to deploy: what keeps them apart.

- the app starts without the model libraries (its image does not hold them, and it starts in a
  second instead of loading five models);
- every setting that existed before the split is still a setting of the app;
- the speech service imports nothing of the app beyond the files its image is given
  (deploy/speech.Dockerfile.dockerignore), so a change elsewhere never restarts it.
"""

import ast
import subprocess
import sys
from pathlib import Path

from tutor.config import Settings
from tutor.speech.settings import SpeechSettings

SERVER = Path(__file__).resolve().parents[2]
REPO = SERVER.parent
SRC = SERVER / "src"
MODEL_LIBRARIES = ("mlx", "mlx_whisper", "torch", "onnxruntime", "transformers", "kokoro", "vieneu")

# the settings of the one-process app, 2026-12-05 (before tutor/speech/settings.py existed)
BEFORE_THE_SPLIT = frozenset(
    """host port allowed_origins fake direct_link direct_down direct_down_max_lessons
    direct_public turn_when turn_key_id turn_key_token turn_ttl_s early_stt stun_servers
    cf_team_domain cf_aud owner_email max_live_lessons reconnect_grace_s admin_emails model effort
    disable_thinking claude_oauth_token claude_cwd eval_model eval_timeout_s eval_min_turns
    eval_min_seconds stt_repo smart_turn_repo smart_turn_file voice_en voice_en_pitch_semitones
    voice_en_max_stretch voice_vi voice_vi_pitch_semitones voice_en_gain_db voice_vi_gain_db
    english_in_vi_voice pronunciation pron_repo journal_dir log_file mlx_cache_mb gpu_log_every_s
    debug_audio_dir tts_sample_rate turn_complete_threshold force_commit_silence_s
    normal_turn_threshold low_score_wait_s silence_nudge_s max_silence_nudges ready_check
    ready_wait_s leave_after_s live_needs_course min_utterance_s no_speech_drop
    compression_ratio_drop short_turn_words short_turn_wait_s unfinished_wait_s
    unclear_word_probability camera_mode max_frames_per_session frame_min_gap_turns face_away_s
    avatar db_path""".split()  # noqa: SIM905
)


def test_the_app_starts_without_the_model_libraries():
    code = (
        "import sys, tutor.main; "
        f"print(','.join(m for m in {MODEL_LIBRARIES!r} if m in sys.modules))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == ""


def test_every_setting_from_before_the_split_is_still_a_setting_of_the_app():
    assert set(Settings.model_fields) >= BEFORE_THE_SPLIT
    app = Settings(_env_file=None)  # type: ignore[call-arg]
    speech = SpeechSettings(_env_file=None)  # type: ignore[call-arg]
    for name in SpeechSettings.model_fields:  # one definition, so one default
        assert getattr(app, name) == getattr(speech, name)
    assert app.speech_url is None  # the models in this process unless a service is named


def test_the_same_environment_names_reach_both(monkeypatch):
    monkeypatch.setenv("TUTOR_VOICE_EN", "af_heart")
    monkeypatch.setenv("TUTOR_MLX_CACHE_MB", "256")
    for settings in (Settings(_env_file=None), SpeechSettings(_env_file=None)):  # type: ignore[call-arg]
        assert (settings.voice_en, settings.mlx_cache_mb) == ("af_heart", 256)


# ---------- what each image is made of ----------
# the one pattern an ignore file may hold: what Python writes next to the sources it runs
NOISE = "**/__pycache__"


def allowed(service: str) -> tuple[list[str], list[str]]:
    """The paths an image is given and those taken back out, from its ignore file: a first line
    `*`, then `!path` (given) and plain `path` (taken out). Folders and files only, no patterns:
    scripts/windows/emma-deploy.ps1 reads the same lines to tell what a commit changed."""
    text = (REPO / "deploy" / f"{service}.Dockerfile.dockerignore").read_text()
    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.startswith("#") and line.strip() != NOISE
    ]
    assert lines[0] == "*", f"{service}: the list must start by leaving everything out"
    given = [line[1:] for line in lines[1:] if line.startswith("!")]
    taken = [line for line in lines[1:] if not line.startswith("!")]
    for path in given + taken:
        assert not set(path) & set("*?[]"), f"{service}: {path} is a pattern, not a path"
    for path in given:  # what is taken out may be something only a build makes (web/dist)
        assert (REPO / path).exists(), f"{service}: {path} does not exist"
    for path in taken:
        assert inside(REPO / path, given), f"{service}: {path} is taken out of nothing given"
    return given, taken


def inside(path: Path, roots: list[str]) -> bool:
    relative = path.relative_to(REPO).as_posix()
    return any(relative == root or relative.startswith(root.rstrip("/") + "/") for root in roots)


def tutor_imports(path: Path) -> set[Path]:
    """The files of the `tutor` package a file imports, wherever in the file it does so."""
    found: set[Path] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        names: list[str] = []
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        elif isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        for name in names:
            if name != "tutor" and not name.startswith("tutor."):
                continue
            base = SRC.joinpath(*name.split("."))
            for candidate in (base.with_suffix(".py"), base / "__init__.py"):
                if candidate.exists():
                    found.add(candidate)
    return found


def closure(start: Path, but: frozenset[Path] = frozenset()) -> set[Path]:
    """Every file of `tutor` that importing `start` reads, not going through those in `but`."""
    seen: set[Path] = set()
    todo = [start]
    while todo:
        path = todo.pop()
        if path in seen or path in but:
            continue
        seen.add(path)
        todo.extend(tutor_imports(path))
        package = path.parent / "__init__.py"  # importing a module runs its packages too
        while package.exists() and SRC in package.parents:
            todo.append(package)
            package = package.parent.parent / "__init__.py"
    return seen


def test_the_speech_image_is_given_every_file_the_speech_service_imports():
    given, taken = allowed("speech")
    needed = closure(SRC / "tutor" / "speech" / "main.py")
    missing = sorted(
        p.relative_to(REPO).as_posix() for p in needed if not inside(p, given) or inside(p, taken)
    )
    assert missing == []


def test_the_speech_image_is_given_no_more_of_the_app_than_it_imports():
    """A file in the list that the service does not import would restart it for nothing."""
    given, _taken = allowed("speech")
    needed = closure(SRC / "tutor" / "speech" / "main.py")
    extra = sorted(
        path
        for path in given
        if path.startswith("server/src/tutor/")
        and path.endswith(".py")
        and (REPO / path) not in needed
    )
    assert extra == []


def test_the_app_image_holds_the_app_and_leaves_the_model_engines_out():
    given, taken = allowed("app")
    speech = SRC / "tutor" / "speech"
    engines = speech / "engines"
    # speech/local.py loads the models in the app's own process, for an app with no speech
    # service (the Mac): the image leaves it out, with all that only it reaches
    in_image = closure(SRC / "tutor" / "main.py", but=frozenset({speech / "local.py"}))
    assert not any(engines in p.parents for p in in_image)
    assert (
        sorted(
            p.relative_to(REPO).as_posix()
            for p in in_image
            if not inside(p, given) or inside(p, taken)
        )
        == []
    )
    assert inside(engines / "kokoro.py", taken)
    # what it is given of tutor/speech is what it imports: a change to the rest of the speech
    # service does not restart the app
    kept = {p.name for p in speech.glob("*.py") if not inside(p, taken)}
    assert kept == {p.name for p in in_image if p.parent == speech}


def test_the_web_image_is_made_of_the_web_app_only():
    given, taken = allowed("web")
    assert sorted(given) == ["deploy/web-publish.sh", "web"]
    assert {"web/dist", "web/node_modules"} <= set(taken)  # the image builds its own


def test_every_dockerfile_copies_only_what_its_list_gives():
    """A COPY of something the ignore file leaves out fails the build on the Windows machine."""
    for service in ("app", "speech", "web"):
        given, _taken = allowed(service)
        dockerfile = (REPO / "deploy" / f"{service}.Dockerfile").read_text()
        for line in dockerfile.splitlines():
            parts = line.split()
            if not parts or parts[0] != "COPY" or parts[1].startswith("--from"):
                continue
            for source in parts[1:-1]:
                source = source.rstrip("/")
                assert any(
                    root == source or root.startswith(source + "/") or source.startswith(root + "/")
                    for root in given
                ), f"{service}: COPY {source} is not in the list"
