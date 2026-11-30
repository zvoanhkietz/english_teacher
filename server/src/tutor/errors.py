"""Domain errors. Only the orchestrator turns these into client `error` messages."""

from __future__ import annotations


class TutorError(Exception):
    code: str = "internal"
    recoverable: bool = True
    message_vi: str = "Có lỗi xảy ra, bạn thử nói lại nhé."


class LlmAuthError(TutorError):
    code = "llm_auth"
    recoverable = False
    message_vi = (
        "Token Claude trong file .env đã hết hạn hoặc không đúng. "
        "Tạo token mới rồi cập nhật CLAUDE_CODE_OAUTH_TOKEN."
    )


class LlmError(TutorError):
    code = "llm_error"
    message_vi = "Giáo viên đang gặp trục trặc kết nối, bạn nói lại câu vừa rồi nhé."


class SttError(TutorError):
    code = "stt_error"
    message_vi = "Mình chưa nghe rõ, bạn nói lại giúp mình nhé."


class TtsError(TutorError):
    code = "tts_error"
    message_vi = "Giọng nói của giáo viên bị lỗi, câu trả lời vẫn hiện ở phụ đề."


class ModelLoadError(TutorError):
    code = "model_load"
    recoverable = False
    message_vi = "Không nạp được model. Xem log của server để biết chi tiết."


class ProtocolError(TutorError):
    code = "protocol_error"
    message_vi = "Dữ liệu gửi lên server không hợp lệ."


class StorageError(TutorError):
    code = "storage_error"
    message_vi = "Không lưu được dữ liệu học tập. Buổi học vẫn tiếp tục bình thường."


class NotFoundError(TutorError):
    code = "not_found"
    message_vi = "Không tìm thấy dữ liệu được yêu cầu."


class Forbidden(TutorError):
    code = "forbidden"
    recoverable = False
    message_vi = "Yêu cầu bị từ chối. Bạn tải lại trang rồi thử lại nhé."


class ValidationFailed(TutorError):
    code = "validation_failed"
    message_vi = "Dữ liệu nhập chưa hợp lệ. Bạn kiểm tra lại giúp mình nhé."


class EvaluationError(TutorError):
    code = "evaluation_failed"
    message_vi = "Chưa chấm được buổi học này. Bạn bấm “Chấm lại” sau ít phút nhé."
