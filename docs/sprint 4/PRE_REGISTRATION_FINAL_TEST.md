# Pre-Registration Freeze — Final Test Lockbox (`SPEC.md` v5.2)

- **Ngày khóa (Freeze Date):** `2026-12-20`
- **Git Tag mục tiêu:** `v1.0-pretest-freeze`
- **Script thực thi duy nhất:** [`scripts/run_final_test.py`](../../scripts/run_final_test.py)
- **Tệp Lockbox:** `output/data/flood_test_lockbox.parquet` (`100,194` dòng, `2023-01-01` → `2024-12-05`)
- **Trạng thái trước khi mở:** Đã hoàn tất Phase 0–4 trên `output/data/flood_master_pretest.parquet` (`377,438` dòng, 0 dòng Test); `pytest tests/` = **`120 passed, 20 warnings`**.

---

## 1. Hashes (SHA-256) của Toàn Bộ Artifacts Đã Khóa

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `output/data/flood_master_pretest.parquet` | 32,388,918 | `A857A5B47BC21BEF70E09E849CEB0239AA2545386C3A4E80358C6B60BF2E43C5` |
| `output/data/flood_test_lockbox.parquet` | 8,302,910 | `1C3FA104D76065BD149BF2E534B83E1CFCC622D76980A694AD5EDF352AC4142F` |
| `output/phase2_models/tables/s2_1_fit_constants.json` | 1,699 | `B3414F0B59BB21C06C783BCD17277EC1F52A31F539A67FAF58591BE4EC024CCC` |
| `output/phase2_models/tables/m0_coefficients.csv` | 8,848 | `13C7D16FC3A60202220113D24E4F85CD0299E8941A9EB55A668F14C373443EB4` |
| `output/phase2_models/models/m1_bundle.joblib` | 636,330 | `CCAB0427E2AF37F829BE9BA0E41D9524C680C66AF725310B3FF8D63977EC193E` |
| `output/phase2_models/models/m2_bundle.joblib` | 827,452 | `0D53B278140A5D50B140FDFE2BCD8D604ACB973BF48022076250A899DCAE3D2F` |
| `output/phase2_models/models/m3_bundle.joblib` | 694,718 | `9A628AD5094CD67E2C36F6AB2DCEEF082C20EBF441BE11937369B39A9A4014D8` |
| `output/phase3_conformal_shap/models/final_conformal_bundle_pretest.joblib` | 4,039,820 | `E365B1ABD12A9AF4716C85E4A2D7017EDE8E5BEFA0B12691D83027F3151A8260` |
| `output/phase3_conformal_shap/tables/rolling_origin_metadata.json` | 3,059 | `9AC1B48776395C324550C557D8A1C594F5C317C8642E2E6F767C9A75B418A514` |
| `output/phase3_conformal_shap/tables/s3_4_rq2_decision.json` | 2,332 | `01DC09F7C14EC7151FAB64E08FD86E4DCA6E1B27312EF8BF539B59C5A2C2A934` |
| `output/phase4_selective/tables/s4_2_locked_config_pretest.json` | 542 | `215EA9C862C3A2CB76746EC2F2B1B0BCAFFB0D563B211F28A19C595BCCDD3A60` |

---

## 2. Siêu Tham Số & Cấu Hình Đã Khóa

- `SEED = 42`
- `Q90_train` (`core_net_loss_real_2020`, USD 2020): **`189,467.39978383319`**
- `nominal_coverage = 0.90` (`alpha = 0.10`), `n_min_stratum = 200`, `maturity_days = 180`
- **V3 Mondrian Time-Weighted:** `half_life_days = 730.0` (chọn từ 3-fold rolling-origin)
- **V4 Mondrian Delayed-Feedback ACI:** `gamma = 0.02`, biên `[0.01, 0.30]`, cập nhật batch ngày theo tier (chọn từ 3-fold rolling-origin; kiểm định `ACI(gamma=0) == V2` đã pass)
- **RQ2 (`SHAP_model`):** ĐÃ ĐÓNG **`negative_drop_shap_from_routing`** → `retain_shap_in_routing = false`, `shap_weight = 0.0`
- **Fixed-`tau` khóa trên Validation 2020 (80% target):**
  - `CQR USD-width`: `tau_width_80 = 149,728.898569` USD 2020
  - `Predicted-Loss`: `tau_pred_80 = 24,291.047706` USD 2020
- **Bootstrap:** County-cluster bootstrap, `B = 500`, `seed = 42` (KHÔNG dùng year-cluster 2 năm).

---

## 3. Các Giả Thuyết & Phép So Sánh Đăng Ký Trước

1. **RQ1 (Chính):** So sánh cặp `V4 (Delayed ACI) - V0 (Pooled Split)` tại tầng **`Sparse`** bằng county-cluster bootstrap 95% CI. Báo cáo thêm độ lệch trung bình theo ô `(year, tier)` và tỷ lệ fallback Mondrian. Các phép so sánh `V1 - V0`, `V2 - V0`, `V3 - V0` tại `Sparse` là thứ cấp và hiệu chỉnh **Holm**.
2. **RQ2:** Đã kết luận **âm tính** trên `Fold 2 Dev (2020)` trước khi mở Test → không đưa `SHAP_model` vào routing score trên Test.
3. **RQ3 (Chính):** So sánh **`CQR USD-width` vs `Predicted-Loss`** tại **`80%` automation** bằng thước đo chính **`Serious Share Error`** (county-cluster bootstrap 95% CI). Báo cáo kèm `pAURC-WAPE`, `pAURC-SER`, `pAURC-SeriousShareError` trên lưới `60/65/70/75/80/85%`, `Oracle-Error`, `Oracle-Serious`, và tỷ lệ tự duyệt thực tế của `fixed_tau` (không tính pAURC cho `fixed_tau`).
4. **Kiểm toán công bằng SVI (`SPEC.md` §11):** Báo cáo coverage, automation rate tại 80%, `SER`, và `Serious Share Error` theo 4 tứ phân vị `svi_rpl_themes`.
5. **Stress-test mô tả (`SPEC.md` §8 & §11):** Leave-One-Event-Out cho **Hurricane Helene**, **Hurricane Milton**, và **bỏ cả hai** — chỉ mô tả, không gọi là 95% CI chính, không dùng để tune.
6. **Quy tắc cấm sau khi mở Test:** Tuyệt đối không refit, không thay đổi siêu tham số, không đổi định nghĩa metric hay loại bỏ bất kỳ kết quả bất lợi nào. Mọi chạy lại ngoài bản ghi khóa duy nhất phải bị chặn bởi `run_final_test.py`.
