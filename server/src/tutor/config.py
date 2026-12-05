"""Runtime settings. Thresholds live here, never inline in code."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
# The app only answers its own Mac: requests must name one of these hosts.
ALLOWED_HOSTS = ("127.0.0.1", "localhost")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TUTOR_", extra="ignore", frozen=True)

    host: str = "127.0.0.1"
    port: int = 8787
    allowed_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://localhost:8787",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8787",
    )
    fake: bool = False
    # Reached through Cloudflare Access (e.g. from a phone): its team domain and the
    # application's AUD tag, used to check the login token Cloudflare sends with each request.
    # a direct path (WebRTC) for what the device sends, beside the socket (see direct_link.py)
    direct_link: bool = True
    # her audio also goes down the direct path when it is open (the socket still carries a copy:
    # the device plays whichever comes first), so it does not cross Cloudflare either
    direct_down: bool = True
    # ...only while at most this many lessons go on (its encryption shares the lessons' loop)
    direct_down_max_lessons: int = Field(default=1, ge=0, le=8)
    # a TURN relay (Cloudflare Realtime) so the direct path also works away from home (turn.py);
    # empty: the direct path stays on the home network
    # straight over the internet first when away from home (each side then learns the other's
    # public address), the TURN relay only when that fails; false: always the relay away
    direct_public: bool = True
    # when the TURN relay is offered: "socket_slow" (the default) only once a device's socket
    # turned slow and the direct path had not opened (straight, then the socket, then the paid
    # relay); "always" with every offer
    turn_when: Literal["socket_slow", "always"] = "socket_slow"
    turn_key_id: str = ""
    turn_key_token: SecretStr | None = None
    turn_ttl_s: int = Field(default=3600, ge=300, le=86400)
    # transcribe what the learner said while their device still waits to be sure they finished
    # (session/early_stt.py): Emma answers ~0.6 s sooner, the answer itself is the same
    early_stt: bool = True
    # tell a device and this Mac their public addresses, so they also meet across networks
    stun_servers: tuple[str, ...] = (
        "stun:stun.l.google.com:19302",
        "stun:stun.cloudflare.com:3478",
    )
    cf_team_domain: str | None = None  # "<team>.cloudflareaccess.com"
    cf_aud: str | None = None
    # the account that owns the profiles made before accounts existed, and this Mac's own page
    owner_email: str | None = None
    max_live_lessons: int = Field(default=2, ge=1, le=8)  # lessons with Emma at the same time
    # how long a lesson whose device dropped waits for it to come back (session/parking.py);
    # 0: it ends at once, as before
    reconnect_grace_s: float = Field(default=90.0, ge=0, le=600)
    admin_emails: tuple[str, ...] = ()  # the accounts that may open the admin page

    # Claude
    # Measured 2026-11-30 with the teacher prompt: claude-sonnet-5 without thinking = 0.68 s to
    # first token (sonnet 5.5 low effort = 0.97 s; thinking cannot be disabled on 5.5 models).
    model: str = "claude-sonnet-5"
    effort: Literal["low", "medium", "high"] | None = None
    disable_thinking: bool = True
    claude_oauth_token: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("CLAUDE_CODE_OAUTH_TOKEN")
    )
    claude_cwd: Path = PROJECT_ROOT / "data" / "claude_cwd"
    # grading after each lesson: one extra Claude call (None = the teacher's model)
    eval_model: str | None = None
    eval_timeout_s: float = 90.0
    # shorter lessons are kept but not graded: under about five learner sentences the grader
    # has to leave the speaking skills out anyway, and a grading costs as much as such a lesson
    eval_min_turns: int = 5
    eval_min_seconds: float = 90.0

    # speech
    stt_repo: str = "mlx-community/whisper-large-v3-turbo"
    smart_turn_repo: str = "pipecat-ai/smart-turn-v3"
    smart_turn_file: str = "smart-turn-v3.2-cpu.onnx"
    # Chosen by ear on 2026-12-04 from every Kokoro US voice at its own pitch and +2: af_bella
    # raised a little (the earlier af_heart +4 sounded shrill, "chói tai"); and from every VieNeu
    # female voice at +0/+1/+2: Ngọc Linh +2, which also speaks ~12% quicker (tts/vieneu_engine).
    voice_en: str = "af_bella"
    voice_en_pitch_semitones: float = 2.0
    # how much longer her English may be made after it is read, for the slowness a beginner's
    # pace asks for (tts/stretch.py); 1.0 turns it off and gives a pause after the sentence
    voice_en_max_stretch: float = Field(default=1.3, ge=1.0, le=1.6)
    voice_vi: str = "Ngọc Linh"
    voice_vi_pitch_semitones: float = 2.0
    # how much louder each voice is sent (dB; tts/level.py): learners on phones found her quiet
    # at full volume; English was 5 dB softer than Vietnamese (measured 2026-12-05)
    voice_en_gain_db: float = Field(default=6.0, ge=-12.0, le=12.0)
    voice_vi_gain_db: float = Field(default=2.0, ge=-12.0, le=12.0)
    # quoted English inside her Vietnamese is said by the English voice (tts/voices.py)
    english_in_vi_voice: bool = True
    # pronunciation scoring of practice sentences (a phoneme recogniser, ~1.3 GB of memory)
    pronunciation: bool = True
    pron_repo: str = "facebook/wav2vec2-lv-60-espeak-cv-ft"

    # local lesson journal (text only, no audio/images) for reviewing and tuning lessons
    journal_dir: Path | None = PROJECT_ROOT / "data" / "logs"
    # the server log also to this file (rotated, tutor/logging_setup.py); unset: stdout only.
    # compose.emma.yaml sets it: a container's stdout is gone after each deploy
    log_file: Path | None = None
    # GPU memory (tutor/gpu_memory.py): cap on the buffers MLX keeps cached, in MB (unset: no
    # cap, as on the Mac; compose.emma.yaml sets 256 for the 8 GB card), and how often the card's
    # memory is logged while lessons go on (0: never)
    mlx_cache_mb: int | None = Field(default=None, ge=0)
    gpu_log_every_s: float = Field(default=60.0, ge=0)
    # learner utterances as WAV on this Mac, to debug turn-taking (set empty to disable)
    debug_audio_dir: Path | None = PROJECT_ROOT / "data" / "debug" / "utterances"
    tts_sample_rate: int = 24000

    # turn-taking (seconds / probabilities)
    turn_complete_threshold: float = 0.65
    # journals (3 lessons, 56 low-score turns): ~1 in 4 continue, mostly before the score is
    # even in (that cancels this wait); later continuations merge via cancel-and-resend
    force_commit_silence_s: float = 1.2
    # a whole sentence (not short, not dangling): finished from this score, and this much
    # waited after a lower one (session/state.py TurnRules); 0.65 and 1.2 give the old rules
    normal_turn_threshold: float = Field(default=0.30, ge=0.0, le=1.0)
    low_score_wait_s: float = Field(default=0.6, ge=0.2, le=3.0)
    silence_nudge_s: float = 10.0
    max_silence_nudges: int = 2
    # Emma opens with "Are you ready to start?" in fixed words; Claude is asked nothing until
    # the learner answers. Nobody answers (then, or later in the lesson): she asks again, says
    # goodbye and the lesson closes by itself (session/reducer.py)
    ready_check: bool = True
    ready_wait_s: float = 15.0
    leave_after_s: float | None = 30.0  # None: a silent lesson stays open
    # a live lesson needs a course, then the placement test; free talk is limited per lesson
    # and per day (learner/access.py). Off for the fake-engine browser tests.
    live_needs_course: bool = True
    min_utterance_s: float = 0.3
    no_speech_drop: float = 0.6
    compression_ratio_drop: float = 2.4
    short_turn_words: int = 3
    short_turn_wait_s: float = 1.5
    unfinished_wait_s: float = 2.5
    unclear_word_probability: float = 0.6

    # camera: photos go to Claude only when vision_policy allows (see llm/vision_policy.py)
    camera_mode: Literal["off", "eco", "rich"] = "eco"
    max_frames_per_session: int = 8
    frame_min_gap_turns: int = 5
    face_away_s: float = 5.0
    avatar: bool = True

    # learner profiles and lesson history (SQLite). None = in memory: nothing is kept (tests)
    db_path: Path | None = PROJECT_ROOT / "data" / "tutor.db"


def load_settings(env_file: Path | None = PROJECT_ROOT / ".env") -> Settings:
    """App entry point loads .env (personal token); tests pass env_file=None."""
    if env_file is not None and env_file.exists():
        return Settings(_env_file=env_file)
    return Settings()
