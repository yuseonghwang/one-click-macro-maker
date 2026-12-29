"""핵심 기능 패키지(녹화·재생·단축키·안전·해상도·편집·템플릿).

GUI(Qt)와 분리되어 있어 화면 없이도 import·테스트할 수 있다.
Qt 신호 래퍼(core.macro_engine)는 필요할 때 직접 import 한다.
"""
from .action_manager import (  # noqa: F401
    add_action,
    copy_indices,
    delete_indices,
    duplicate_indices,
    make_wait_action,
    move_down,
    move_to,
    move_up,
    paste_actions,
    recompute_timeline,
    rename_action,
    set_coordinates,
    set_delay,
    set_key,
    total_duration_ms,
    update_action,
)
from .backends import (  # noqa: F401
    InputBackend,
    InputBackendError,
    MockBackend,
    MockInputListener,
    PyAutoGUIBackend,
    PynputInputListener,
    create_playback_backend,
    get_default_backend,
    get_screen_size,
    input_backend_available,
)
from .hotkey_manager import (  # noqa: F401
    HotkeyError,
    HotkeyManager,
    default_hotkeys,
    find_conflicts,
    hotkey_display,
    normalize_hotkey,
    parse_hotkey,
)
from .keyboard_recorder import (  # noqa: F401
    KeyboardRecorder,
    compose_hangul,
    normalize_key_token,
    normalize_pynput_key,
)
from .mouse_recorder import MouseRecorder  # noqa: F401
from .playback import (  # noqa: F401
    PlaybackError,
    PlaybackResult,
    PlaybackState,
    PlaybackWorker,
    ProgressInfo,
    STATE_LABELS,
    cycle_duration_ms,
    estimate_total_ms,
    format_duration,
    play_blocking,
    summarize_actions,
    total_iterations_for,
)
from .recorder import Recorder, RecordingResult  # noqa: F401
from .resolution import (  # noqa: F401
    Resolution,
    needs_scaling,
    scale_actions,
    scale_point,
    scaling_preview,
)
from .safety_manager import (  # noqa: F401
    MAX_INFINITE_ITERATIONS,
    SafetyIssue,
    SafetyManager,
)
from .templates import TemplateInfo, build_template, list_templates, template_keys  # noqa: F401
