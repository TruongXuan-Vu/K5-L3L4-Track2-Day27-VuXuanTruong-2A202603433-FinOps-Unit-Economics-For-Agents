# Bài làm Ngày 27 · FinOps

Họ tên: Vũ Xuân Trường
Mã sinh viên: 2A202603433

> Trả lời ngắn gọn, dẫn số liệu bạn chạy được. Câu hỏi đầy đủ nằm trong README của từng bài.

## Bài 1 · Unit economics

1. **Per call:** A (Sonnet) $0.0100/call, B (Haiku) $0.0005/call → B rẻ hơn **20 lần**. **Per resolved ticket:** A $0.1652, B $0.6486 → B **đắt hơn 3,93 lần**. Term chiếm phần lớn cost của B là **human escalation**: 30 ticket không resolved × $1.50 = **$45.00 trên tổng $45.40 (99,1%)**; model call chỉ $0.20, tool $0.20.
2. Gọi x là cost escalation mỗi ticket. Tổng cost A = $3.20 + 8x (92 resolved), B = $0.40 + 30x (70 resolved). Cho A/92 = B/70 → 70(3.20 + 8x) = 92(0.40 + 30x) → **x ≈ $0.0851/ticket**. Vì giả định thực tế $1.50 lớn hơn ~17,6 lần, cấu hình Haiku luôn thua per resolved ticket.
3. "Requests served" và "per token" bỏ qua **retry, escalation và human handoff** — đúng những chi phí mà một model rẻ nhưng kém chính xác tạo ra. B phục vụ nhiều call hơn (4 vs 3) và rẻ 20×/call nhưng chỉ giải quyết 70% ticket, nên mỗi ticket được giải quyết thực sự tốn gần 4× A. Tối ưu theo per call sẽ khuyến khích hạ chất lượng và đẩy chi phí sang người/ kênh khác.

## Bài 2 · Visibility & attribution

1. Report trả lời **acme tốn nhất: $0.1320 (40,8%)**, sau đó lawfirm $0.1160 (35,8%), startup_x $0.0487 (15,1%), còn **`(untagged)` $0.0270 (8,3%)**. Phần untagged làm câu trả lời không trọn vẹn: 8,3% spend prod không gắn được tenant, nên tenant tốn nhất thật sự có thể nằm trong đó; phần này cũng không thể chargeback. Lưu ý tách biệt: 8,3% là thiếu tag `tenant`, còn **5,8% spend prod thiếu tag bắt buộc** (`req-007` thiếu `user_id`, `req-008` thiếu `feature`; `req-012` thiếu tenant nhưng tenant không bắt buộc).
2. Luật ở gateway: **làm giàu tag từ context tin cậy thay vì tin client** — `user_id` lấy từ JWT/API key, `tenant` từ mapping key→org, `model` từ route config, `env` từ môi trường deploy; `feature` lấy từ header/route bắt buộc. Sau khi enrich mà vẫn thiếu thì trả **HTTP 400 kèm danh sách field thiếu** (không silent-default). Rollout theo kiểu warn → enforce để không chặn nhầm client hợp lệ. Như vậy valid request luôn được inject đủ tag, còn request thiếu `feature` là request sai contract.
3. Nên bắt đầu bằng **showback**. Rủi ro: showback không có hệ quả tài chính nên team có thể **phớt lờ report, tag hygiene không cải thiện** và tỉ lệ untagged tiếp tục tồn tại. (Nếu đi thẳng chargeback, rủi ro là tranh chấp hoá đơn do cost chung/untagged chưa phân bổ đúng.)

## Bài 3 · Routing & cascade theo Pareto

1. Với gate 90%, chọn **ngưỡng 0.6**: resolution 90,5%, escalation 17,4%, **$0.00199/resolved** so với baseline Sonnet $0.00819 → **tiết kiệm 75,6%**. Ngưỡng 0.5 chỉ đạt 87,4% nên trượt gate.
2. Với `human_cost_usd=1.5`, ngưỡng tối ưu nhảy lên **1.0 (escalate 100%)**, $0.03454/resolved — thậm chí **đắt hơn 1,2%** so với gọi thẳng Sonnet ($0.03413). Lý do: một câu trả lời sai tốn $1.50 handoff, gấp ~500 lần cost một call Sonnet (~$0.003), nên **tối đa hoá resolution quan trọng hơn tiết kiệm call**; cascade chỉ còn là overhead. Ở ngưỡng 0.6, cost là $0.15945/resolved.
3. Tại **ngưỡng 1.0**, cascade đắt hơn Sonnet-only: total $8.4493 vs $8.0470 (**+5,0%**), $0.00860 vs $0.00819/resolved. Cơ chế: mọi ticket đều **trả cả hai lần call** (Haiku rồi Sonnet), trong khi resolution bằng đúng Sonnet-only (98,3%) → trả thêm ~$0.00041/ticket mà không thêm chất lượng.
4. Tập eval là giả lập (seed 42, confidence tổng hợp), nên trước production cần: kiểm **calibration của confidence trên traffic thật**, dùng eval set đại diện theo feature/tenant và held-out, replay trace production, đo **human escalation cost và resolution thật** thay vì proxy, chạy canary/A-B với SLO latency/TTFT, theo dõi drift và định kỳ quét lại ngưỡng, kèm rollback.

## Bài 4 · Prompt caching

1. Hit rate hoà vốn (Sonnet): **20,8% với TTL 5 phút**, **51,3% với TTL 1 giờ**. Chỉ nên trả premium cho TTL 1 giờ khi cùng prefix được tái sử dụng **xa hơn 5 phút nhưng trong 1 giờ** (session dài, batch job, tenant lưu lượng thấp) và hit rate kỳ vọng > 51,3%; nếu reuse dồn trong vài phút thì 5m là đủ.
2. "Order ID lên đầu" làm **prefix thay đổi mỗi request** → cache key khác nhau → gần như miss toàn bộ (mô phỏng: 2 hit/8 miss so với 9 hit/1 miss của layout ổn định trước). Mỗi miss vẫn **ghi cache với write premium 1,25×** trên toàn prefix, nên vừa trả premium vừa gần như không có read → cost cao hơn không cache.
3. Sau khi cache hit 80%, output chiếm **$0.005/$0.01004 ≈ 49,8%** cost request. Đòn bẩy tiếp theo là **giảm output token** (trả lời ngắn, structured output, `max_tokens`, budget cho reasoning), rồi routing/cascade và Batch API.
4. Đã chạy trên **llama.cpp** (`llama-server` 1.1.0 đi kèm Ollama, model `llama3.2:latest` Q4_K_M, CPU-only, context 2048, prompt ~506 token, `cache_prompt=true`), 10 request/layout:
   - **Prefix ổn định trước:** 10/10 hit, tái dùng 486/506 token; TTFT median **330,7 ms** (320–360 ms).
   - **Order ID lên đầu:** 2/10 hit (chỉ khi lặp đúng order A1, B2), 8 miss phải xử lý lại ~502 token; TTFT median **5.516,9 ms** (hit ~135 ms, miss ~5.520 ms).
   - Order-first chậm hơn **16,7×**, hit rate 100% → 20%. (Stable-first đạt 10/10 vì warmup dùng cùng prefix; cold start sẽ là 9/10, khớp mô phỏng 9/1 vs 2/8.) Script: `ex04_prompt_caching/llama_prefix_experiment.py`; dữ liệu: `llama_prefix_results.csv`.

## Bài 5 · Semantic-cache trap

1. Ở ngưỡng 0.85: 8 hit, **7 false hit → false-hit rate 88%**. Một false hit nghĩa là khách hỏi đơn #48291 nhưng nhận câu trả lời của đơn #48213 — sai trạng thái/hoàn tiền/huỷ đơn, **rò rỉ thông tin giữa khách**, có thể dẫn tới hành động sai (huỷ/refund nhầm) và mất niềm tin.
2. Tăng lên 0.95 **không phải lời giải**: các cặp near-miss đạt 0,892–0,930, paraphrase đạt 0,509–0,924, nên không có ngưỡng nào tách được hai nhóm. Ở 0.95 cache còn **0 hit** — mất toàn bộ lợi ích; ở 0.90 vẫn 6/7 false. Vấn đề là **cấu trúc** (trùng gần như toàn bộ từ ngữ, chỉ khác một chữ số), không phải ngưỡng.
3. Entity guard chỉ bắt token có chữ số, nên bỏ sót: **phủ định** ("có" vs "không"), **ngày/ số lượng viết bằng chữ** ("ngày mai" vs "hôm qua", "một" vs "hai"), tên sản phẩm/ thành phố, đại từ, đảo trật tự từ, lỗi chính tả. Nó cũng không phân biệt loại entity nếu trùng dãy số.
4. Đã đo bằng **`gemini-embedding-001`** trên 16 cặp: paraphrase mean **0,9634** (0,9296–0,9955), near-miss mean **0,9080** (0,8595–0,9500). So với trigram offline (paraphrase 0,747 / near-miss 0,898), paraphrase tăng mạnh nhưng near-miss cũng tăng, nên **khoảng cách trung bình còn hẹp hơn** (0,055 so với 0,151). Ở ngưỡng 0,85: 16 hit, **8 false hit (50%)** — cả 8 near-miss vẫn lọt; 0,90 còn 5 false; 0,95 mới 0 false nhưng chỉ còn 5/8 paraphrase (hit 31%). Vậy bẫy **không nhẹ đi**: tỉ lệ false-hit giảm từ 88% xuống 50% chủ yếu vì true hit tăng, còn nguy cơ tuyệt đối vẫn là 8/8 near-miss. Entity guard ở 0,85 vẫn cho 8 hit, 0 false. Script: `ex05_semantic_cache_trap/real_embedding_eval.py`; dữ liệu: `gemini_embedding_results.csv`.

## Bài 6 · Log sampling

1. Đo được **50.000 → 8.538 log, giảm 5,9×** (giữ 17,1%). Thấp hơn "10–100×" vì policy vẫn giữ **100% trace must-keep** (ERROR 2%, WARN 5%, chậm >10s 3%, cost >$1 1%, chồng lấn → ~10% trace = 100% log của chúng), và **10% INFO** trên phần còn lại. INFO chiếm 60% log nên sàn giữ lại khoảng 0,9 × 0,6 × 10% ≈ 5,4% cộng ~10% must-keep ≈ 17%; DEBUG 1% chỉ cắt được 40% × 99%.
2. Dùng chung `bucket(trace_id)` để quyết định **nhất quán cho cả trace**: hoặc giữ đủ 10 log, hoặc bỏ cả trace. Nếu tung đồng xu riêng từng log, trace bị **đứt đoạn**, mất context các bước trước và có thể bỏ đúng bước gây lỗi; quyết định cũng không tái lập được giữa các service.
3. "Chậm >10s" và "cost >$1" là **outcome-based**, chỉ biết sau khi trace kết thúc → cần **tail sampling**. Head sampling quyết định lúc bắt đầu nên không thể biết latency/cost; nó sẽ giữ các outlier này theo tỉ lệ 10% INFO, tức **bỏ mất ~90% đúng những trace cần điều tra** (và outlier cost rất hiếm nên gần như không bao giờ được giữ).
4. Để debug pattern request bình thường mà không vỡ ngân sách: thay vì giữ 10% INFO rải rác, giữ **100% log cho một cohort trace bình thường nhỏ và tất định** (1–5% theo bucket) — được trace trọn vẹn để đọc; hoặc nâng INFO cho một feature/tenant tại một thời điểm; giảm DEBUG xuống thấp hơn, rút ngắn retention INFO, và theo dõi `log_cost` như một budget.

## Bài 7 · Cut-validation gate

1. Ứng viên rẻ nhất là **100% Haiku ($0.00049/resolved, −94%)**, nhưng bị loại vì `eval_below_min` (0.818 < 0.90) và `eval_regression` (giảm 0.102 > 0.02). Tiết kiệm không bù được mất chất lượng.
2. Scale-to-zero giữ eval 0.92 và giảm 17% cost nhưng FAIL: p95 latency **9.400 ms > 4.000**, p95 TTFT **8.900 ms > 800** (cold start ở 2/20 mẫu). Cách giữ phần lớn tiết kiệm: **giữ warm pool tối thiểu 1 replica** thay vì về 0, hoặc pre-warm theo lịch/dự báo traffic; chỉ scale-to-zero trong khung không có traffic SLO và route request cold-start sang hosted fallback; dùng snapshot/restore để giảm cold start.
3. Ứng viên order-ID-first làm cost **tăng 11%** ($0.0091 vs $0.00819) nên phải FAIL `no_savings`. Gate phải chặn cả trường hợp cost không giảm (kể cả bằng) vì đó **không phải một lần cắt cost**: nó thêm write premium gần như không có hit, tức thêm độ phức tạp và rủi ro mà lợi ích bằng 0 hoặc âm.
4. Gắn script vào **CI bắt buộc** cho mọi thay đổi router/model/config (replay eval set + fixture latency), và chạy **pre-deploy ở staging** trước khi rollout từng lần cắt cost; có thể chạy định kỳ như canary. Quyền override nên thuộc **FinOps owner + engineering lead (2 người)**, kèm exception có thời hạn, lý do và kế hoạch rollback — không cho một dev tự bỏ qua gate.
