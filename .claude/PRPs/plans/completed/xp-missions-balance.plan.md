# Plan: Cân lại XP, nhiệm vụ và thi lên bậc (động lực đi cùng nghiêm túc)

## Summary

Rà soát luật XP / Lv / bậc (A1…C1) và nhiệm vụ bằng code và dữ liệu thật của 4 ngày đầu
(01–04/12/2026, 6 học viên, chỉ đọc). Khung thiết kế đúng hướng, nhưng phần chấm nhiệm vụ đang
phạt cả người cố gắng thật: **chưa ai đạt một nhiệm vụ nào**, và XP đang đến từ huy hiệu thay vì
nhiệm vụ. Plan này sửa 4 lỗi đúng/sai, thêm mức kết quả "Hoàn thành", cho thanh XP một khoảng
dự trữ, và thêm công cụ đo tỉ lệ đạt để chỉnh ngưỡng bằng số liệu.

## User Story

Là học viên, tôi muốn mỗi buổi cố gắng thật đều được ghi nhận, và chỉ mất điểm khi tôi bỏ dở
hoặc làm ẩu, để tôi có động lực học đều mà bậc của tôi vẫn phản ánh đúng năng lực.

## Problem → Solution

Nhiệm vụ chấm như bài thi (đạt = giữa bậc trở lên, sai là trừ XP) → nhiệm vụ là bài luyện có ba
mức kết quả; sự nghiêm túc đến từ cam kết tuần, năng lực đo riêng và bài thi lên bậc.

## Metadata

- **Complexity**: Large
- **Source PRD**: N/A (tiếp nối `completed/competency-and-effort.plan.md`, `breakthrough-realms.plan.md`)
- **PRD Phase**: N/A
- **Estimated Files**: ~22 (12 server, 5 web, 5 test mới hoặc sửa)

---

## Kết quả rà soát

### Phần đã hợp lý, giữ nguyên

| Luật | Vì sao hợp lý |
|---|---|
| Hai sổ tách rời: năng lực (`competency.py`) và nỗ lực (`effort.py`) | XP không mua được trình độ; trình độ chỉ đổi khi có đo |
| Thanh XP theo bậc, 10 Lv, 4 400 → 13 200 XP; nhiệm vụ trả XP như nhau ở mọi bậc trong khi yêu cầu tăng | Càng lên cao càng khó kiếm XP, đúng ý ban đầu |
| Mở bài thi lên bậc khi thanh đầy **và** 6 kỹ năng ≥ 70/100 trong bậc | Vừa cần chăm, vừa cần giỏi thật |
| Trần XP ngày 250 / 400; loại nhiệm vụ thứ 3 trong ngày trả nửa | Chống cày; một ngày đủ 3 nhiệm vụ được 150–218 XP nên trần hiếm khi chạm |
| Trượt chỉ trừ lần đầu, làm lại không giới hạn | Khuyến khích luyện lại |
| Năng lực giảm dần sau 7 ngày không luyện (nửa đời 21–111 ngày) | Buộc luyện đều |
| Cam kết tuần: thiếu ngày −40/ngày, hụt nhiệm vụ tuần −100 | Nghiêm túc đến từ sự đều đặn |

Nhịp lên bậc theo thiết kế (đạt đủ 3 nhiệm vụ, 5 ngày/tuần ≈ 1 100 XP/tuần): A1 4 tuần, A2 6,
B1 8, B2 10, C1 12. Năng lực thật tăng chậm hơn thế, nên cửa "6 kỹ năng ≥ 70" mới là cái hãm
thật (xem V6).

### Số liệu thật (4 ngày, 6 học viên; có cả các buổi thử của chủ app)

| Chỉ số | Giá trị |
|---|---|
| Buổi có nhiệm vụ (không kể xếp lớp) | 12: **0 đạt**, 7 trượt, 4 bỏ dở, 1 không ghi XP |
| XP cộng | 2 352: huy hiệu 1 640 (70%), xếp lớp 600 (26%), nói tự do 112 (5%), **nhiệm vụ 0** |
| XP trừ | luật đòi −342, thực trừ −211 (phần còn lại rơi vào thanh đã về 0) |
| Nhiệm vụ gợi ý bị bấm "Bỏ qua" | 19 |

### Vấn đề tìm thấy

| # | Vấn đề | Bằng chứng | Mức |
|---|---|---|---|
| V1 | **Vòng chơi thừa bị tính vào điểm.** Emma chạy nhiều vòng hơn yêu cầu, điểm là trung bình tất cả | Đọc theo A1 cần 6 câu, Emma cho 15 câu: 56 điểm (cần 60). Hai câu đầu được 0%; 6 câu tốt nhất trong 8 câu đầu là 66 | Lỗi |
| V2 | **Thiếu vòng do nhịp của Emma, học viên chịu phạt** | Một bé nói 8 lượt trong 5 phút, Emma mới hỏi 2/4 vòng: "trượt", −12 XP. Một buổi 11 lượt, 5 phút, 1/4 vòng: "bỏ dở", −35 | Lỗi |
| V3 | **Xếp lớp trả XP hai lần.** Bài thứ hai mở được trong lúc bài đầu đang chấm | Một học viên: +100 lúc 13:48:01 và +100 lúc 13:52 (bài hai tạo lúc 13:48:00) | Lỗi |
| V4 | **Kẹt vĩnh viễn trước bài thi lên bậc.** Kỹ năng được xếp thấp hơn bậc của thanh XP bị chặn ở đỉnh bậc cũ (x.99), trong khi bài thi đòi bậc mới + 0,70. Thi từng kỹ năng đã bỏ nên không còn cách mở | Một học viên thanh A2: Từ vựng đứng 99, cần 170, trần 99. Tương tác cũng vậy | Lỗi |
| V5 | **Điểm lúc chơi và điểm giám khảo lệch rất xa.** Emma chấm dễ lúc chơi, giám khảo chấm lại nghiêm, XP theo giám khảo | 85 → 10, 67 → 50, 55 → 40, 50 → 22. Ca 85 → 10: bé chỉ nhắc lại câu hỏi Emma mớm, Emma vẫn cho 10/10. Giám khảo đúng, điểm lúc chơi sai | Thiết kế |
| V6 | **Ngưỡng đạt = giữa bậc.** `evidence.py` coi 60 điểm là giữa bậc; ngưỡng đạt 60/65/70/75. Người ở nửa dưới của bậc mặc định trượt, và trượt là trừ XP | 0/12 đạt | Thiết kế |
| V7 | **Bài luyện kỹ năng yếu nhất không hợp trình độ.** Tương tác luôn là "hỏi lại cho rõ" (`clarify`), kể cả trẻ A1 | Hai lượt của một bé A1: 2/4 vòng rồi 10 điểm | Thiết kế |
| V8 | **Thanh đầy thì XP mới bị bỏ đi** (`apply_xp` chặn ở mức đầy) trong khi vẫn bị trừ khi trượt. Thanh đầy trong ~1–3 tháng, kỹ năng cần lâu hơn: quãng chờ đó nhiệm vụ "+0" | Code `effort.py:135-141` | Thiết kế |
| V9 | **Bỏ dở trừ 50% mỗi lần, kể cả khi làm lại**; trượt chỉ trừ 30% lần đầu | Một hồ sơ bị −35 ba lần trong một ngày vì bỏ dở | Thiết kế |
| V10 | **Hoàn học phí đòi 3 nhiệm vụ đạt mỗi ngày cam kết**, nhiệm vụ tuần chỉ đòi 2. Thiếu 1 trong 3 mỗi ngày là mất 33% phần hoàn | `tuition.py:37` so với `effort.py:81` | Cần chốt |
| V11 | **Huy hiệu kỹ năng mang tên bậc nhưng không đo bậc.** "Phát âm chuẩn · B2 Đèo núi" tính theo điểm buổi học (so với bậc của chính mình), nên một hồ sơ đang A2 nhận tên B2 sau 4 ngày | Sổ điểm thật | Ghi nhận, chưa làm |

Hai điều không phải lỗi nhưng nên biết: ở Lv 1 với 0 XP mọi khoản trừ đều rơi vào khoảng không
(bảo vệ người mới, giữ nguyên); khi nhiệm vụ bắt đầu trả XP thì huy hiệu sẽ tự lùi về khoảng
10–20% thu nhập, nên chưa cần giảm thưởng huy hiệu.

### Trả lời ngắn cho ba câu hỏi

1. **XP / Lv / bậc:** khung đúng, cần sửa hai mép của thanh (V8) và lỗi kẹt (V4).
2. **Nhiệm vụ:** chưa hợp lý. Đang chấm như bài thi và phạt lỗi của chính app (V1, V2, V5, V7).
3. **Cần cải thiện:** có, theo thứ tự: sửa lỗi (V1–V4) → ba mức kết quả (V6, V9) → dự trữ XP (V8)
   → đo tỉ lệ đạt hằng tuần rồi mới chỉnh các ngưỡng 60/65/70/75.

Mục tiêu sau khi làm: **65–80% lượt làm nghiêm túc được "Đạt" hoặc "Hoàn thành"**; "Đạt" vẫn là
mốc duy nhất tính cho bộ ba ngày, nhiệm vụ tuần, lộ trình và hoàn học phí.

---

## Quyết định cần chủ app chốt (đã có đề xuất mặc định)

| # | Câu hỏi | Đề xuất | Nếu không đồng ý |
|---|---|---|---|
| Q1 | Thêm mức "Hoàn thành" (chơi đủ vòng, thiếu ≤ 20 điểm): +50% XP, không trừ, không tính là đạt? | Có | Bỏ Task 5 |
| Q2 | Thanh XP có dự trữ 30% trên mức đầy, mang sang bậc mới khi thi đạt? | Có | Bỏ Task 8 |
| Q3 | Hoàn học phí tính 2 nhiệm vụ đạt mỗi ngày cam kết thay vì 3? | Có (khớp nhiệm vụ tuần) | Bỏ Task 9 |
| Q4 | Sửa dữ liệu đã lệch: thu lại +100 xếp lớp trả thừa; mở bậc cho kỹ năng đang kẹt? | Mở bậc: có (tự chạy lúc khởi động). Thu lại 100 XP: không, coi như quà | Thêm một dòng `placement_refund` −100 |

---

## UX Design

### Before

```
Thẻ kết quả nhiệm vụ:  ĐẠT / CHƯA ĐẠT (−12 XP) / BỎ DỞ (−20 XP)
Thanh XP đầy:          "A1 · Lv 10/10"  nhiệm vụ đạt: +0 (thanh đã đầy)
```

### After

```
Thẻ kết quả nhiệm vụ:  XUẤT SẮC +50 / ĐẠT +40 / HOÀN THÀNH +20 (làm lại để đạt)
                       CHƯA ĐẠT −12 (chỉ lần đầu) / BỎ DỞ −20 (chỉ lần đầu) / CHƯA TÍNH 0
Thanh XP đầy:          "A1 · Lv 10/10 · dự trữ +350"  nhiệm vụ đạt: +40
```

### Interaction Changes

| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Thẻ kết quả sau buổi | 4 trạng thái | thêm "Hoàn thành", "Chưa tính" | `web/src/ui/mission-result.ts` |
| Luật XP trước nhiệm vụ | không có dòng "Hoàn thành" | có, kèm "bỏ dở chỉ trừ lần đầu" | sinh từ `rules.py` |
| Thanh XP | dừng ở đầy | hiện dự trữ | `web/src/ui/xp.ts` |
| Sổ điểm | | thêm "Hoàn thành nhiệm vụ", "XP dự trữ mang sang" | `REASONS` |
| Trang chủ lúc bài xếp lớp đang chấm | nút xếp lớp vẫn mở | đóng | |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `server/src/tutor/learner/effort.py` | all | Mọi luật XP, thuần |
| P0 | `server/src/tutor/learner/criteria.py` | 97-210 | `MissionFacts`, `MissionResult`, `judge` |
| P0 | `server/src/tutor/learner/game_service.py` | 222-305 | `after_grade`, `_raw_changes` |
| P0 | `server/src/tutor/learner/roadmap_service.py` | `_close_mission`, `_make_daily` | Trạng thái nhiệm vụ sau khi chấm |
| P1 | `server/src/tutor/learner/challenges.py` | 220-235 | `result()` tính điểm thử thách |
| P1 | `server/src/tutor/learner/grading.py` | 293-298, 312-350 | `_challenge`, `_judged` |
| P1 | `server/src/tutor/learner/competency.py` | 124-215 | `ceiling`, `open_band`, `settle` |
| P1 | `server/src/tutor/learner/competency_service.py` | 172-181 | `_placed` |
| P1 | `server/src/tutor/learner/exam_service.py` | 64-72 | `view`: khi nào xếp lớp còn mở |
| P1 | `server/src/tutor/learner/rules.py` | 121-150, 222-228 | Chữ luật XP cho học viên |
| P2 | `server/src/tutor/learner/tuition.py` | 37, 100-107 | Số nhiệm vụ cần cho phần hoàn |
| P2 | `server/src/tutor/llm/prompts.py` | 225-248 | Cách Emma chấm từng vòng |
| P2 | `web/src/ui/mission-result.ts`, `web/src/ui/xp.ts` | all | Thẻ kết quả, thanh XP, sổ điểm |
| P2 | `server/tests/unit/learner/test_effort.py`, `test_criteria.py` | all | Kiểu test phải theo |

## External Documentation

| Topic | Source | Key Takeaway |
|---|---|---|
| Tỉ lệ thành công tối ưu khi học | Wilson et al. 2019, "The Eighty Five Percent Rule for optimal learning" | Học nhanh nhất khi đúng khoảng 85%; dưới ~60% người học nản và bỏ |

Không cần thư viện mới.

---

## Patterns to Mirror

### NAMING_CONVENTION / PURE RULES
// SOURCE: server/src/tutor/learner/effort.py:65-66, 237-262
```python
FAILED_SHARE = 0.3
ABANDONED_SHARE = 0.5

def mission_changes(result, stake, same_type_today=0, kind="", retry=False) -> tuple[XpChange, ...]:
    ...
    if result.abandoned:
        return (XpChange("mission_abandoned", -round(stake * ABANDONED_SHARE), detail),)
    if not result.passed:
        if retry:
            return ()  # practising it again: welcome, the first failure was the cost
        return (XpChange("mission_failed", -round(stake * FAILED_SHARE), detail),)
```
Hằng số viết HOA kèm chú thích một dòng; luật là hàm thuần trả tuple `XpChange`; `reason` là khoá
ổn định, chữ tiếng Việt nằm ở web (`REASONS`).

### RESULT DATACLASS
// SOURCE: server/src/tutor/learner/criteria.py:114-122
```python
@dataclass(frozen=True, slots=True)
class MissionResult:
    passed: bool
    score: int  # what was achieved
    threshold: int  # what was needed
    excellent: bool = False
    abandoned: bool = False  # stopped before it could be judged
    reduced: bool = False
    why_vi: str = ""  # one line for the learner
```
Thêm cờ mới ở cuối với giá trị mặc định `False` để báo cáo cũ vẫn đọc được.

### ERROR_HANDLING / LOGGING_PATTERN
// SOURCE: server/src/tutor/learner/roadmap_service.py (`start`)
```python
if mission.status != "suggested" and not again:
    log.warning("roadmap.mission_not_open", mission=mission_id[:12], status=mission.status)
    return None
```
`structlog`, tên sự kiện `vùng.việc`, id cắt 12 ký tự, không log nội dung học viên.

### ONE-TIME REPAIR AT STARTUP
// SOURCE: server/src/tutor/learner/game_service.py:143-148
```python
async def startup(self) -> None:
    """XP earned under the old level curve is placed on the new one, once."""
    async with self._lock:  # never between a reward's read and its write
        moved = await self._repo.migrate_curve(self._clock().isoformat())
    if moved:
        log.info("game.curve_migrated", profiles=moved)
```
Gọi từ `LearnerService._catch_up` (`service.py:247-251`). Sửa dữ liệu phải chạy lại được nhiều lần
mà không đổi gì thêm.

### TEST_STRUCTURE
// SOURCE: server/tests/unit/learner/test_effort.py:13-30
```python
def passed(score=70, threshold=65, **more) -> MissionResult:
    return MissionResult(True, score, threshold, **more)

def test_gains_climb_the_floors_and_stop_at_a_full_bar():
    assert ef.apply_xp(1, 100, 30, 0) == (1, 130, 30)
    assert ef.apply_xp(10, 400, 100, 0) == (10, 440, 40)  # only what fits is applied
```
Tên test là một câu nói rõ luật; không mock cho luật thuần; test tích hợp dùng fixture `env`
(`tests/integration/test_game_flow.py`) và đặt `service.game.badge_xp = False`.

---

## Files to Change

| File | Action | Justification |
|---|---|---|
| `server/src/tutor/learner/challenges.py` | UPDATE | `counted()`: N vòng tốt nhất trong N+2 vòng đầu |
| `server/src/tutor/learner/grading.py` | UPDATE | `_challenge` chấm trên các vòng được tính; báo cáo thêm `void`, `complete` |
| `server/src/tutor/learner/criteria.py` | UPDATE | `MissionResult.void`, `.complete`; `MissionFacts` không đổi |
| `server/src/tutor/learner/effort.py` | UPDATE | `mission_complete`, bỏ dở trừ một lần, dự trữ thanh XP |
| `server/src/tutor/learner/game_service.py` | UPDATE | `void` không đổi XP; xếp lớp trả một lần; mang dự trữ sang bậc mới |
| `server/src/tutor/learner/roadmap_service.py` | UPDATE | Trạng thái sau `void` / `complete` / bỏ dở; bài luyện theo bậc |
| `server/src/tutor/learner/missions.py` | UPDATE | `drill_for(..., band)` |
| `server/src/tutor/learner/exam_service.py` | UPDATE | Xếp lớp đóng khi một bài đang chờ chấm |
| `server/src/tutor/learner/competency_service.py` | UPDATE | Mở bậc của thanh cho mọi kỹ năng; sửa dữ liệu lúc khởi động |
| `server/src/tutor/learner/service.py` | UPDATE | Gọi bước sửa dữ liệu trong `_catch_up` |
| `server/src/tutor/learner/tuition.py` | UPDATE | `MISSIONS_PER_DAY = 2` (nếu Q3 = có) |
| `server/src/tutor/learner/rules.py` | UPDATE | Chữ luật XP mới |
| `server/src/tutor/llm/prompts.py` | UPDATE | Emma không cho điểm vòng mà mình đã mớm lời |
| `server/src/tutor/api/schemas.py` | UPDATE | `GameSummaryOut.reserve` |
| `web/src/api/schemas.ts` | UPDATE | `reserve`, `void`, `complete` (đều `.optional()`/`.catch`) |
| `web/src/ui/mission-result.ts` | UPDATE | Verdict "complete", "void" |
| `web/src/ui/xp.ts` | UPDATE | `REASONS`, thanh có dự trữ |
| `web/src/pages/badges.ts` | UPDATE | `LEDGER_NOTE` |
| `scripts/spikes/mission_stats.py` | CREATE | Tỉ lệ đạt theo loại và bậc, nguồn XP (chỉ đọc) |
| `server/tests/unit/learner/test_{challenges,criteria,effort,competency,tuition}.py` | UPDATE | Luật mới |
| `server/tests/integration/test_{game,exam,roadmap}_flow.py` | UPDATE | Luồng mới |
| `web/tests/unit/*` | UPDATE | Thẻ kết quả, thanh XP |

## NOT Building

- Không đổi các ngưỡng đạt 60/65/70/75 trong plan này: đo hai tuần bằng `mission_stats.py` trước.
- Không đổi thưởng XP của huy hiệu, không gắn huy hiệu kỹ năng vào bậc thật (V11): để sau.
- Không thêm "nợ XP" dưới Lv 1.
- Không đổi phí, tỉ lệ hoàn, bài thi cuối khoá, trần XP ngày, luật cam kết tuần, độ giảm năng lực.
- Không đổi cách chấm của giám khảo (vẫn nghiêm, vẫn quyết định điểm).
- Không sửa XP đã ghi trong sổ của học viên, trừ quyết định Q4.

---

## Step-by-Step Tasks

### Task 1: Chỉ tính N vòng tốt nhất trong N+2 vòng đầu (V1)
- **ACTION**: Thêm `counted()` vào `challenges.py`, dùng trong `grading._challenge`.
- **IMPLEMENT**: `SPARE_ROUNDS = 2`. `counted(rounds, asked: int) -> tuple[Round, ...]`: lấy
  `rounds[: asked + SPARE_ROUNDS]`; nếu nhiều hơn `asked` thì giữ `asked` vòng có giá trị cao nhất
  (`percent` nếu có, không thì `points / max_points`), **giữ thứ tự gốc**. `_challenge` gọi
  `challenge_result(counted(rounds, asked.rounds), asked.rounds, asked.pass_score)`.
- **MIRROR**: PURE RULES.
- **IMPORTS**: `from tutor.learner.challenges import counted`.
- **GOTCHA**: `evidence.py:142` vẫn dùng **tất cả** các vòng (năng lực phải trung thực): không đổi.
  `_challenge` được gọi sau khi `checked()` đã áp điểm giám khảo; giữ thứ tự đó. Nhánh không có
  `band` (`challenge_result(rounds)`) không đổi.
- **VALIDATE**: test: 15 vòng `[0,0,61,78,72,57,96,29,…]`, hỏi 6 → điểm 66, `rounds == 6`; đúng 6
  vòng → như cũ; 4 vòng khi hỏi 6 → 4 vòng, không đạt.

### Task 2: Kết quả "Chưa tính" khi Emma hỏi chưa đủ vòng (V2)
- **ACTION**: `MissionResult.void: bool = False`; xử lý ở `criteria`, `effort`, `game_service`,
  `roadmap_service`, `grading.mission_report`.
- **IMPLEMENT**: Trong `_judge_scored`, trước nhánh bỏ dở: nếu `f.challenge_rounds < c.rounds` và
  `f.learner_turns >= c.rounds` → `MissionResult(False, score, c.pass_score, void=True,
  why_vi=f"Emma mới hỏi {r}/{c.rounds} vòng: buổi này không tính, bạn làm lại được")`.
  `mission_changes`: `if result.void: return ()` ngay đầu (sau nhánh bài thi). `_raw_changes`:
  buổi `void` vẫn là một ngày luyện (`counted = True`). `_close_mission`: `void` → trạng thái
  `"suggested"`, không `add_try`. `mission_report` thêm `"void": r.void`; chỗ đọc lại
  (`grading.py:398`) dùng `bool(raw.get("void"))`.
- **MIRROR**: RESULT DATACLASS; cách `is_slip` đang được xử lý ("not a try").
- **GOTCHA**: Chỉ áp cho nhiệm vụ thường. Bài thi (`CHECKPOINT`, `FINAL`, `BREAKTHROUGH`,
  `PLACEMENT`) giữ luật riêng.
- **VALIDATE**: test đơn vị: 2/4 vòng, 8 lượt → `void`; 2/4 vòng, 3 lượt → như cũ (trượt); 1/4
  vòng, 1 lượt → `abandoned`. Test tích hợp: sau buổi `void` không có dòng XP nào, nhiệm vụ mở lại.

### Task 3: Xếp lớp chỉ một lần (V3)
- **ACTION**: Sửa `ExamService.view` và `GameService._raw_changes`.
- **IMPLEMENT**: `view`: `waiting = await self._repo.count_exams(profile.id, PLACEMENT, "active")`;
  `placement_open = not placed and taken == 0 and waiting == 0`. `_raw_changes`: với
  `mission.kind == "placement"` và đạt, nếu `await self._repo.has_event(profile_id,
  "placement_done", …)` đã có thì trả `((), True)`.
- **GOTCHA**: `has_event` so cả `detail` (`sqlite_game.py:358`); `placement_done` có `detail` là
  "18/8". Thêm một hàm kho `has_reason(profile_id, reason)` thay vì lạm dụng `has_event`.
  Bài xếp lớp bỏ dở trả về `"suggested"` nên vẫn làm lại được: giữ.
- **VALIDATE**: test tích hợp: mở bài, kết thúc buổi, **chưa chấm** → `placement_open` là false;
  chấm hai bài xếp lớp đạt → một dòng `placement_done`.

### Task 4: Bậc của thanh XP mở cho mọi kỹ năng (V4)
- **ACTION**: `CompetencyService._placed` và một bước sửa lúc khởi động.
- **IMPLEMENT**: Sau `settle` trong `_placed`: `top = cp.band_index(cp.overall(states, today))`
  (bậc tổng, cũng là bậc `placed_in` đặt cho thanh); mọi kỹ năng có `secured_band < top` →
  `cp.open_band(state, top)`. Thêm `CompetencyService.open_realm(profile_id, realm) -> int` (số
  kỹ năng đã mở, dùng `open_band`, lưu bằng `save_states`). `LearnerService._catch_up`: sau
  `game.startup()`, với mỗi hồ sơ có `game_state.realm` khác None gọi `open_realm`; log
  `competency.realm_opened` khi có thay đổi.
- **MIRROR**: ONE-TIME REPAIR AT STARTUP; `open_band` vốn chạy lại không đổi gì.
- **GOTCHA**: Không nâng `ability`: kỹ năng vẫn ở điểm đã đo, chỉ hết bị chặn trần. `overall()` có
  thể trả None khi chưa kỹ năng nào đủ tin cậy: khi đó bỏ qua.
- **VALIDATE**: test đơn vị với trạng thái như ca thật (bậc thanh 1, Từ vựng `secured_band=0`,
  0,99): sau `open_realm` trần là 1,99 và `breakthrough(...)` không còn kỹ năng nào có trần <
  ngưỡng. Chạy hai lần: lần hai trả 0.

### Task 5: Mức "Hoàn thành" (V6) — cần Q1
- **ACTION**: `MissionResult.complete`, `effort.mission_changes`, trạng thái nhiệm vụ.
- **IMPLEMENT**: `COMPLETE_MARGIN = 20` (criteria), `COMPLETE_FACTOR = 0.5` (effort).
  `_judge_scored`: chơi đủ vòng và `c.pass_score - COMPLETE_MARGIN <= score < c.pass_score` →
  `complete=True`, `why_vi=f"Hoàn thành: {score} điểm, cần {c.pass_score} để đạt"`.
  `_judge_talk`: đủ lượt, đủ tỉ lệ nói, không quá tiếng Việt, chỉ thiếu phần chất lượng của
  `_talk_quality` → `complete=True`. `mission_changes`: `if result.complete: return () if retry
  else (XpChange("mission_complete", round(stake * COMPLETE_FACTOR), detail),)`.
  `CAPPED_REASONS` thêm `"mission_complete"`. `_close_mission`: `complete` → `"failed"` +
  `add_try` (để nút "Làm lại" hiện, lần sau là `retry`).
- **GOTCHA**: `PASSED_REASONS` (`sqlite_game.py`) **không** thêm `mission_complete`: bộ ba ngày,
  nhiệm vụ tuần, hoàn học phí và huy hiệu chỉ đếm "Đạt". Lộ trình (`update_mastery`) không đổi.
  Bài thi không có mức này.
- **VALIDATE**: test: 50/66 → `complete`, +35 cho nhiệm vụ 70 XP; làm lại và lại `complete` → 0;
  làm lại và đạt → +70; 40/65 → trượt −21.

### Task 6: Bỏ dở chỉ trừ lần đầu (V9)
- **ACTION**: `mission_changes` và `_close_mission`.
- **IMPLEMENT**: `if result.abandoned: return () if retry else (XpChange("mission_abandoned",
  …),)`. `_close_mission`: bỏ dở mà không phải `is_slip` → `add_try` rồi mới đặt `"suggested"`.
- **GOTCHA**: `GradeExtra.retry` đọc `mission.tries > 0` **trước** khi buổi này được đếm
  (`roadmap_service.grade_context`): giữ thứ tự đó.
- **VALIDATE**: test tích hợp: bỏ dở hai lần cùng một nhiệm vụ → một dòng `mission_abandoned`.

### Task 7: Bài luyện kỹ năng yếu nhất theo bậc (V7)
- **ACTION**: `missions.drill_for` nhận `band`; `_make_daily` truyền vào.
- **IMPLEMENT**: `LOW_BAND_DRILL = {"interaction": "free_talk"}`, `LOW_BAND = 0` (A1).
  `drill_for(skill_name, candidates, band=1)`: ở `band <= LOW_BAND` dùng `LOW_BAND_DRILL` nếu có.
  `_make_daily`: `band = await self.band_of(profile, SKILL_DRILL[focus])` trước khi gọi.
- **GOTCHA**: `station_type(station, avoid)` đã tránh trùng loại với bài luyện. `free_talk` là cỡ
  `standard` (70 XP, tối đa 20 phút): bộ ba của ngày thành 70 + 70 + 40, vẫn dưới trần 250.
- **VALIDATE**: test: tương tác yếu nhất, bậc 0 → `free_talk`; bậc 1 → `clarify`.

### Task 8: Dự trữ trên thanh đầy (V8) — cần Q2
- **ACTION**: `effort.py`, `game_service.py`, `api/schemas.py`, web.
- **IMPLEMENT**: `RESERVE_SHARE = 0.3`; `bar_cap(realm) = realm_xp(realm) + round(realm_xp(realm)
  * RESERVE_SHARE)`; `apply_xp` chặn ở `bar_cap`; `reserve(state) = max(0, bar(...) -
  realm_xp(...))`; `is_full` không đổi. `after_grade`: `carry = reserve(state)` **trước**
  `_breakthrough`; khi sang bậc mới thêm `XpChange("reserve_carried", carry)` sau dòng
  `breakthrough_passed`. `GameSummaryOut.of`: `bar=min(bar, bar_needed)`, `xp=min(xp, xp_needed)`,
  thêm `reserve`. Web: thanh hiện "dự trữ +N", `REASONS.reserve_carried = "XP dự trữ mang sang"`.
- **MIRROR**: PURE RULES; `floor_of` đã chặn Lv ở 10 nên không cần cột DB mới.
- **GOTCHA**: `placed_in` và `migrate_level` chặn ở `realm_xp`: giữ. Trượt bài thi lên bậc vẫn trừ
  30% thanh: người có đủ dự trữ vẫn còn thanh đầy và thi lại sau 3 ngày, đúng ý "dự trữ là đệm".
  Sửa `test_gains_climb_the_floors_and_stop_at_a_full_bar` và ghi chú `ledgerNote` ở `xp.ts`.
- **VALIDATE**: `apply_xp(10, 400, 100, 0) == (10, 500, 100)`; đầy cả dự trữ thì `applied == 0`;
  thi đạt với dự trữ 350 → thanh mới 750.

### Task 9: Hoàn học phí tính 2 nhiệm vụ mỗi ngày (V10) — cần Q3
- **ACTION**: `tuition.MISSIONS_PER_DAY = 2`.
- **GOTCHA**: `missions_needed` đi ra API (`course_schemas.py:92`) và trang khoá học: chỉ đổi số.
  Khoá đang chạy được lợi ngay; ghi vào memory `credit-economy-decisions`.
- **VALIDATE**: `test_tuition.py`: khoá 4 tháng, 5 ngày/tuần cần ~171 thay vì ~257.

### Task 10: Emma không cho điểm vòng mình đã mớm lời (V5)
- **ACTION**: `prompts.py:238-244` (clarify) và dòng quick_fire.
- **IMPLEMENT**: Thêm vào clarify: nếu phải nói hộ câu hỏi thì vòng đó là `asked="no"`; nhắc lại
  lời Emma không phải là hỏi. Thêm vào quick_fire: `correct="yes"` chỉ khi câu trả lời đúng ý
  **và** là một câu đúng ngữ pháp ở trình độ của họ.
- **GOTCHA**: Giữ nguyên số vòng trong prompt: số vòng thật đến từ `describe_for_teacher`. Chạy
  `make test-models` nếu có test prompt.
- **VALIDATE**: test prompt hiện có vẫn qua; xem lại 3 buổi thật sau khi triển khai.

### Task 11: Công cụ đo tỉ lệ đạt
- **ACTION**: `scripts/spikes/mission_stats.py` (cạnh `xp_sim.py`).
- **IMPLEMENT**: Mở DB bằng `sqlite3.connect("file:…?mode=ro", uri=True)`; in theo tuần: số lượt
  và tỉ lệ Đạt / Hoàn thành / Trượt / Bỏ dở / Chưa tính theo `missions.type` × `band`; XP theo
  `reason`; phần XP trừ không áp được. Không in tên học viên.
- **VALIDATE**: chạy trên bản sao DB, khớp các số trong bảng "Số liệu thật".

### Task 12: Chữ luật và giao diện
- **ACTION**: `rules.xp_rules`, `rules.NOTE`, `mission-result.ts`, `xp.ts`, `badges.ts`.
- **IMPLEMENT**: `xp_rules` thêm `XpRule("Hoàn thành, thiếu dưới 20 điểm (làm lại để đạt)",
  f"+{round(stake * ef.COMPLETE_FACTOR)}")`, sửa dòng bỏ dở thành "(chỉ lần đầu)". Web: Verdict
  `"complete"` nhãn "HOÀN THÀNH", `"void"` nhãn "CHƯA TÍNH"; `REASONS.mission_complete`.
- **GOTCHA**: Trường mới trong zod phải `.optional()` hoặc `.catch(false)`, không `.default()`.
- **VALIDATE**: `npx vitest run`, `npx tsc --noEmit`, chụp thẻ kết quả ở 390px.

---

## Testing Strategy

### Unit Tests

| Test | Input | Expected Output | Edge Case? |
|---|---|---|---|
| counted keeps the best N of the first N+2 | 15 vòng, hỏi 6 | 6 vòng, điểm 66 | |
| counted with fewer rounds than asked | 4 vòng, hỏi 6 | 4 vòng | ✓ |
| too few rounds but the learner talked | 2/4 vòng, 8 lượt | `void` | ✓ |
| a near miss is complete | 50/66, đủ vòng | `complete`, +50% | |
| complete pays once | `retry=True` | `()` | ✓ |
| abandoning costs once | `abandoned`, `retry=True` | `()` | ✓ |
| the bar keeps a reserve | Lv 10 đầy +100 | (10, 500, 100) | ✓ |
| the reserve is capped | đầy cả dự trữ +50 | applied 0 | ✓ |
| realm opens lagging skills | secured 0, realm 1 | trần 1,99 | ✓ |
| A1 interaction drill | band 0 | `free_talk` | |

### Edge Cases Checklist
- [ ] Buổi chấm lại lần hai không trả XP lần nữa (`has_lesson_xp`)
- [ ] Báo cáo cũ không có `void` / `complete` vẫn đọc được
- [ ] `void` trong bài thi: không áp dụng
- [ ] Thi lên bậc đạt khi không có dự trữ: không sinh dòng `reserve_carried` 0 XP
- [ ] Hai yêu cầu mở xếp lớp cùng lúc (khoá `ExamService._lock`)
- [ ] `open_realm` chạy lại nhiều lần không đổi gì

---

## Validation Commands

### Static Analysis
```bash
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file ruff check . && uv run --no-env-file ruff format --check . && uv run --no-env-file mypy src
cd web && npx tsc --noEmit -p . && npx biome check src tests
```
EXPECT: không lỗi

### Unit Tests
```bash
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file pytest tests/unit/learner -q
```
EXPECT: qua hết

### Full Test Suite
```bash
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file pytest --cov=tutor --cov-fail-under=80 -q
cd web && npx vitest run
```
EXPECT: không hồi quy (hiện tại: 843 server, 605 web)

### Database Validation
```bash
cp data/tutor.db "$SCRATCH/balance.db" && python scripts/spikes/mission_stats.py "$SCRATCH/balance.db"
```
EXPECT: bước sửa lúc khởi động chạy trên **bản sao** mở được 2 kỹ năng của ca V4, lần hai mở 0.
Không có thay đổi schema.

### Browser Validation
Server tạm ở cổng 8790 trên bản sao DB, build vào `--outDir $SCRATCH/dist-e2e`; không đụng cổng
8787, không build vào `web/dist`.

### Manual Validation
- [ ] Thẻ kết quả hiện đúng 6 trạng thái ở 390px
- [ ] Thanh đầy hiện dự trữ; sổ điểm có dòng mới bằng tiếng Việt
- [ ] Trang chủ đóng nút xếp lớp khi bài đang chấm
- [ ] Sau 2 tuần chạy thật: `mission_stats.py` cho Đạt + Hoàn thành trong khoảng 65–80%

---

## Acceptance Criteria
- [ ] V1–V4 có test tái hiện đúng ca thật và qua
- [ ] Lượt làm đủ vòng, thiếu ≤ 20 điểm không còn bị trừ XP
- [ ] Không còn nhiệm vụ nào trả "+0 vì thanh đầy" khi dự trữ còn chỗ
- [ ] "Đạt" vẫn là điều kiện duy nhất của bộ ba ngày, nhiệm vụ tuần, hoàn học phí
- [ ] Chữ luật trước nhiệm vụ khớp sổ điểm
- [ ] Lint, type, test sạch

## Completion Checklist
- [ ] Luật mới là hàm thuần, hằng số có chú thích
- [ ] Không log nội dung học viên
- [ ] Không mock luật thuần
- [ ] README phần XP cập nhật nếu có nhắc luật cũ
- [ ] Không commit secret; plan Docker vẫn để ngoài
- [ ] Học viên đang học: chủ app tự chạy `make start`

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| "Hoàn thành" làm XP quá dễ | Trung bình | Thanh đầy nhanh hơn | Cửa lên bậc vẫn là 6 kỹ năng; trần ngày giữ nguyên; đo bằng Task 11 |
| N+2 vòng bị lợi dụng (im lặng 2 vòng khó) | Thấp | Điểm cao hơn một chút | Chỉ 2 vòng; năng lực vẫn tính mọi vòng |
| Mẫu số liệu nhỏ (4 ngày, có buổi thử của chủ app) | Cao | Chỉnh sai hướng | Không đổi ngưỡng đạt bây giờ; đo lại sau 2 tuần |
| Sửa dữ liệu lúc khởi động trên DB đang dùng | Thấp | Sai bậc kỹ năng | Chỉ nâng `secured_band`, không đổi điểm; thử trên bản sao trước |
| Đổi prompt làm Emma chấm quá chặt lúc chơi | Trung bình | Bé nản giữa buổi | Chỉ hai câu, đúng hai ca đã thấy; xem lại 3 buổi thật |

## Notes
- Số liệu lấy ngày 04/12/2026 từ `data/tutor.db` ở chế độ chỉ đọc; plan không ghi tên học viên.
- Tuần đầu tiên bị trừ XP cam kết sẽ là thứ Hai 14/12 (tuần gia nhập được miễn). Nên xong Task
  1, 2, 5 trước ngày đó, vì nhiệm vụ tuần đếm số nhiệm vụ "Đạt".
- Thứ tự làm đề xuất: Task 1–4 (lỗi) → 6, 7 → 5 → 8 → 9 → 10 → 11, 12.
