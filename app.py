# -*- coding: utf-8 -*-
"""ABC-XYZ Inventory Classification for a pharmacy / pharmaceutical store.

ABC is calculated from consumption value in the selected period:
    sum(monthly demand quantity * unit selling/purchase price)
XYZ is calculated from the coefficient of variation of monthly demand:
    CV = sample standard deviation of monthly demand / mean monthly demand

This is a decision-support prototype, not a validated pharmaceutical ERP or
clinical decision system. Reorder suggestions must be reviewed by a responsible
pharmacy / inventory professional before procurement.
"""

from __future__ import annotations

import io
import json
import math
import os
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, Tuple

import numpy as np
import pandas as pd
import streamlit as st

from config.industry_profiles import (
    INDUSTRY_PROFILES,
    DEFAULT_INDUSTRY
)


APP_DIR = Path(__file__).resolve().parent

try:
    from dotenv import load_dotenv
    load_dotenv(APP_DIR / ".env")
except ImportError:
    pass

DEFAULT_POLICIES = {
    "AX": {
        "priority": "Rất cao",
        "review_days": 1,
        "review": "Rà soát hằng ngày",
        "control": "Kiểm soát chặt; kiểm kê thường xuyên và theo dõi ROP.",
        "replenishment": "Ưu tiên bổ sung theo ROP hoặc min–max; duy trì nguồn cung ổn định.",
        "note": "Giá trị cao, nhu cầu ổn định: ưu tiên độ chính xác tồn kho và khả năng đáp ứng."
    },
    "AY": {
        "priority": "Rất cao",
        "review_days": 3,
        "review": "Rà soát 2–3 ngày/lần",
        "control": "Theo dõi biến động nhu cầu, cập nhật dự báo và kế hoạch cung ứng.",
        "replenishment": "Đặt theo ROP có điều chỉnh; xem xét biến động nhu cầu và mùa vụ.",
        "note": "Giá trị cao, nhu cầu biến động vừa: cần kiểm soát dự báo và tồn kho đệm."
    },
    "AZ": {
        "priority": "Rất cao",
        "review_days": 3,
        "review": "Rà soát ngoại lệ hằng ngày hoặc hằng tuần",
        "control": "Kiểm tra các biến động bất thường và xác minh nhu cầu trước khi bổ sung.",
        "replenishment": "Ưu tiên đặt hàng linh hoạt, chia nhỏ lượng đặt khi phù hợp.",
        "note": "Giá trị cao, nhu cầu biến động mạnh: tránh quyết định bổ sung chỉ dựa trên nhu cầu bình quân."
    },
    "BX": {
        "priority": "Cao",
        "review_days": 7,
        "review": "Rà soát hằng tuần",
        "control": "Kiểm kê định kỳ và theo dõi mức tồn tối thiểu/tối đa.",
        "replenishment": "Bổ sung theo ROP hoặc min–max; cân nhắc gom đơn hàng phù hợp.",
        "note": "Giá trị trung bình, nhu cầu ổn định: có thể chuẩn hóa quy trình kiểm soát."
    },
    "BY": {
        "priority": "Cao",
        "review_days": 7,
        "review": "Rà soát hằng tuần",
        "control": "Theo dõi xu hướng nhu cầu, mùa vụ và các chương trình bán hàng.",
        "replenishment": "Điều chỉnh lượng đặt theo dự báo và kế hoạch nhu cầu.",
        "note": "Giá trị trung bình, nhu cầu biến động vừa: kết hợp ROP và rà soát dự báo."
    },
    "BZ": {
        "priority": "Trung bình",
        "review_days": 7,
        "review": "Rà soát hằng tuần hoặc trước mỗi lần mua",
        "control": "Kiểm soát ngoại lệ và tìm nguyên nhân biến động nhu cầu.",
        "replenishment": "Ưu tiên lượng đặt linh hoạt; xác nhận nhu cầu trước khi bổ sung.",
        "note": "Giá trị trung bình, nhu cầu biến động mạnh: hạn chế đặt lượng lớn thiếu căn cứ."
    },
    "CX": {
        "priority": "Thấp",
        "review_days": 30,
        "review": "Rà soát hằng tháng",
        "control": "Quản lý đơn giản và kiểm kê định kỳ.",
        "replenishment": "Có thể sử dụng min–max hoặc phương pháp 2-bin; cân nhắc gom đơn.",
        "note": "Giá trị thấp, nhu cầu ổn định: tối ưu chi phí quản lý và xử lý đơn hàng."
    },
    "CY": {
        "priority": "Thấp",
        "review_days": 14,
        "review": "Rà soát 2 tuần/lần",
        "control": "Theo dõi xu hướng nhu cầu, mùa vụ và biến động thị trường.",
        "replenishment": "Lập kế hoạch bổ sung theo dự báo; điều chỉnh tồn kho đệm khi cần.",
        "note": "Giá trị thấp, nhu cầu biến động vừa: cần cân đối lượng đặt và mức tồn."
    },
    "CZ": {
        "priority": "Cần xem xét",
        "review_days": 30,
        "review": "Rà soát hằng tháng và định kỳ danh mục",
        "control": "Kiểm tra hàng chậm luân chuyển, tồn kho dư thừa và các tháng không phát sinh nhu cầu.",
        "replenishment": "Chỉ bổ sung khi có căn cứ nhu cầu; xem xét MOQ và thời gian cung ứng.",
        "note": "Giá trị thấp, nhu cầu biến động mạnh: cần đánh giá hiệu quả tồn kho và sự cần thiết của từng mặt hàng."
    },
}
ABC_LABELS = {"A": "Giá trị cao", "B": "Giá trị trung bình", "C": "Giá trị thấp"}
XYZ_LABELS = {"X": "Nhu cầu ổn định", "Y": "Biến động vừa", "Z": "Biến động mạnh"}
Z_VALUES = {90.0: 1.282, 95.0: 1.645, 97.5: 1.960, 99.0: 2.326}
DAYS_PER_MONTH = 30.4375


# ----------------------------- Data ingestion -----------------------------

def _strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text.replace("đ", "d").replace("Đ", "D")


def _norm_col(text: str) -> str:
    text = _strip_accents(text).lower().strip()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


COLUMN_ALIASES = {
    "product_id": {"product_id", "sku", "ma_sp", "ma_san_pham", "ma_hang", "ma_thuoc", "item_code"},
    "product_name": {"product_name", "ten_sp", "ten_san_pham", "ten_thuoc", "item_name", "description"},
    "category": {"category", "nhom_hang", "nhom_thuoc", "phan_loai"},
    "unit": {"unit", "don_vi", "dvt", "uom"},
    "month": {"month", "thang", "date", "ngay", "ky", "period", "ngay_thang"},
    "demand_qty": {"demand_qty", "qty", "quantity", "so_luong", "sl_ban", "san_luong", "luong_tieu_thu"},
    "unit_price": {"unit_price", "don_gia", "gia_ban", "gia_don_vi", "price", "unit_cost"},
    "current_stock": {"current_stock", "on_hand", "ton_kho", "ton_hien_tai", "so_luong_ton", "closing_stock"},
    "lead_time_days": {"lead_time_days", "lead_time", "thoi_gian_dan_hang", "thoi_gian_cung_ung", "lt_days"},
    "min_order_qty": {"min_order_qty", "moq", "so_luong_dat_toi_thieu", "luong_dat_toi_thieu"},
    "shelf_life_days": {"shelf_life_days", "han_su_dung_ngay", "shelf_life"},
    "nearest_expiry_date": {"nearest_expiry_date", "expiry_date", "han_dung_gan_nhat", "ngay_het_han"},
    "is_critical": {"is_critical", "critical_item", "hang_thiet_yeu", "thuoc_thiet_yeu", "critical"},
}


def read_input_file(uploaded_file) -> pd.DataFrame:
    name = uploaded_file.name.lower()
    raw_bytes = uploaded_file.getvalue()
    if name.endswith(".csv"):
        try:
            return pd.read_csv(io.BytesIO(raw_bytes), encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(io.BytesIO(raw_bytes), encoding="cp1258")
    if name.endswith(".xlsx") or name.endswith(".xls"):
        return pd.read_excel(io.BytesIO(raw_bytes))
    raise ValueError("Chỉ hỗ trợ tệp CSV, XLSX hoặc XLS.")


def normalize_data(raw: pd.DataFrame) -> pd.DataFrame:
    if raw is None or raw.empty:
        raise ValueError("Tệp dữ liệu không có dòng dữ liệu.")

    # Map Vietnamese/English headings to the app's canonical schema.
    reverse = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases | {canonical}:
            reverse[_norm_col(alias)] = canonical
    rename = {}
    for col in raw.columns:
        candidate = reverse.get(_norm_col(col))
        if candidate:
            rename[col] = candidate
    df = raw.rename(columns=rename).copy()

    required = ["product_id", "month", "demand_qty", "unit_price"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            "Thiếu cột bắt buộc: " + ", ".join(missing) +
            ". Xem sheet 'Huong_dan' trong file Excel mẫu để biết tên cột."
        )

    df["product_id"] = df["product_id"].astype("string").str.strip()
    df = df[df["product_id"].notna() & (df["product_id"] != "")].copy()
    if df.empty:
        raise ValueError("Không tìm thấy mã sản phẩm hợp lệ.")

    df["month"] = pd.to_datetime(df["month"], errors="coerce")
    if df["month"].isna().any():
        bad = int(df["month"].isna().sum())
        raise ValueError(f"Có {bad} dòng có tháng/ngày không đọc được. Hãy dùng định dạng YYYY-MM hoặc YYYY-MM-DD.")
    df["month"] = df["month"].dt.to_period("M")

    for c in ["demand_qty", "unit_price"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    if df[["demand_qty", "unit_price"]].isna().any().any():
        raise ValueError("Số lượng và đơn giá phải là số; không để trống hai cột này.")
    if (df["demand_qty"] < 0).any():
        raise ValueError("Có số lượng âm. Hãy tách hàng trả lại/điều chỉnh khỏi nhu cầu bán trước khi phân tích.")
    if (df["unit_price"] < 0).any():
        raise ValueError("Đơn giá không được âm.")

    defaults = {
        "product_name": None,
        "category": "Chưa phân loại",
        "unit": "đơn vị",
        "current_stock": 0,
        "lead_time_days": 7,
        "min_order_qty": 1,
        "shelf_life_days": np.nan,
        "nearest_expiry_date": pd.NaT,
        "is_critical": False,
    }
    for col, default in defaults.items():
        if col not in df.columns:
            df[col] = default
    df["product_name"] = df["product_name"].fillna(df["product_id"]).astype(str)
    df["category"] = df["category"].fillna("Chưa phân loại").astype(str)
    df["unit"] = df["unit"].fillna("đơn vị").astype(str)

    for c, default in [("current_stock", 0), ("lead_time_days", 7), ("min_order_qty", 1), ("shelf_life_days", np.nan)]:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(default)
    for c in ["current_stock", "lead_time_days", "min_order_qty", "shelf_life_days"]:
        if (df[c].dropna() < 0).any():
            raise ValueError(f"Cột {c} không được chứa số âm.")
    df["lead_time_days"] = df["lead_time_days"].clip(lower=1)
    df["min_order_qty"] = df["min_order_qty"].clip(lower=1)

    if "nearest_expiry_date" in df.columns:
        df["nearest_expiry_date"] = pd.to_datetime(df["nearest_expiry_date"], errors="coerce")
    else:
        df["nearest_expiry_date"] = pd.NaT

    def to_bool(value):
        if pd.isna(value):
            return False
        if isinstance(value, (bool, np.bool_)):
            return bool(value)
        return str(value).strip().lower() in {"1", "true", "yes", "y", "co", "có", "x"}

    df["is_critical"] = df["is_critical"].apply(to_bool)
    df["consumption_value"] = df["demand_qty"] * df["unit_price"]
    return df


# ------------------------------- ABC / XYZ --------------------------------

def classify_inventory(
    df: pd.DataFrame,
    start_period: pd.Period,
    end_period: pd.Period,
    abc_a_cutoff: float,
    abc_c_share: float,
    cv_x_cutoff: float,
    cv_y_cutoff: float,
    service_levels: Dict[str, float],
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    period_mask = (df["month"] >= start_period) & (df["month"] <= end_period)
    d = df.loc[period_mask].copy()
    if d.empty:
        raise ValueError("Không có dữ liệu trong kỳ được chọn.")

    # Consolidate duplicate product-month rows. Consumption value is summed
    # from row-level quantity * unit price, preserving price changes.
    monthly = (
        d.groupby(["product_id", "month"], as_index=False)
        .agg(demand_qty=("demand_qty", "sum"), consumption_value=("consumption_value", "sum"))
    )
    metadata = (
        d.sort_values(["product_id", "month"])
        .groupby("product_id", as_index=False)
        .tail(1)
        .set_index("product_id")
    )
    sku_value = d.groupby("product_id")["consumption_value"].sum().rename("period_value")
    sku_qty = d.groupby("product_id")["demand_qty"].sum().rename("period_qty")
    output = pd.concat([sku_value, sku_qty], axis=1).join(metadata[
        ["product_name", "category", "unit", "current_stock", "lead_time_days", "min_order_qty", "shelf_life_days", "nearest_expiry_date", "is_critical"]
    ], how="left")

    # Build a monthly series per SKU. Gaps between first and last observation
    # are filled with zero. The input template asks for an explicit row per
    # SKU-month (including zero-sales months), which is the preferred approach.
    monthly_by_sku = {sku: g.set_index("month")["demand_qty"] for sku, g in monthly.groupby("product_id")}
    month_stats = []
    for sku in output.index:
        s = monthly_by_sku[sku]
        first_month = max(start_period, s.index.min())
        last_month = min(end_period, s.index.max())
        full_months = pd.period_range(first_month, last_month, freq="M")
        series = s.reindex(full_months, fill_value=0).astype(float)
        n_months = int(series.size)
        mean_demand = float(series.mean()) if n_months else 0.0
        std_demand = float(series.std(ddof=1)) if n_months >= 2 else np.nan
        cv = (std_demand / mean_demand) if n_months >= 3 and mean_demand > 0 and pd.notna(std_demand) else np.nan
        if n_months < 3 or not np.isfinite(cv):
            xyz = "N/D"
        elif cv < cv_x_cutoff:
            xyz = "X"
        elif cv <= cv_y_cutoff:
            xyz = "Y"
        else:
            xyz = "Z"
        month_stats.append((sku, n_months, mean_demand, std_demand, cv, xyz))
    stats = pd.DataFrame(
        month_stats,
        columns=["product_id", "months_observed", "avg_monthly_demand", "std_monthly_demand", "cv", "xyz"],
    ).set_index("product_id")
    output = output.join(stats)

    # ABC uses cumulative value thresholds. Each item is assigned according
    # to the cumulative share BEFORE that item; therefore an indivisible SKU
    # can make the actual segment share overshoot a configured boundary.
    total_value = float(output["period_value"].sum())
    output = output.sort_values(["period_value", "product_id"], ascending=[False, True]).copy()
    if total_value <= 0:
        output["abc"] = "N/D"
        output["cumulative_value_share"] = 0.0
        output["value_share"] = 0.0
    else:
        output["value_share"] = output["period_value"] / total_value
        output["cumulative_value_share"] = output["value_share"].cumsum()
        prior_share = output["cumulative_value_share"] - output["value_share"]
        b_boundary = 1.0 - (abc_c_share / 100.0)
        output["abc"] = np.where(
            output["period_value"] <= 0,
            "C",
            np.where(prior_share < abc_a_cutoff / 100.0, "A", np.where(prior_share < b_boundary, "B", "C")),
        )

    output["abc_xyz"] = np.where(output["xyz"].isin(["X", "Y", "Z"]), output["abc"] + output["xyz"], "N/D")

    # Safety stock uses monthly aggregated demand as an approximation:
    # sigma_daily ~= sigma_month / sqrt(30.4375), then sigma_LT = sigma_daily*sqrt(LT).
    # This assumes roughly independent daily demand and reasonably stable lead time.
    output["service_level_pct"] = output["abc"].map(service_levels).fillna(95.0)
    output["z_value"] = output["service_level_pct"].map(Z_VALUES).fillna(1.645)
    output["avg_daily_demand"] = output["avg_monthly_demand"] / DAYS_PER_MONTH
    output["lead_time_demand"] = output["avg_daily_demand"] * output["lead_time_days"]
    output["safety_stock"] = (
        output["z_value"]
        * output["std_monthly_demand"].fillna(0)
        * np.sqrt(output["lead_time_days"] / DAYS_PER_MONTH)
    ).apply(lambda x: int(math.ceil(max(0, x))))
    output["reorder_point"] = np.ceil(output["lead_time_demand"] + output["safety_stock"]).astype(int)
    output["review_days"] = output["abc_xyz"].map({k: v["review_days"] for k, v in DEFAULT_POLICIES.items()}).fillna(30).astype(int)
    output["target_stock_level"] = np.ceil(
        output["avg_daily_demand"] * (output["lead_time_days"] + output["review_days"]) + output["safety_stock"]
    ).astype(int)
    raw_order = (output["target_stock_level"] - output["current_stock"]).clip(lower=0)
    calculated_order = np.ceil(raw_order / output["min_order_qty"]).astype(int) * output["min_order_qty"].astype(int)
    # Do not issue a quantity suggestion for SKUs without a reliable XYZ segment.
    output["suggested_order_qty"] = np.where(output["abc_xyz"] == "N/D", 0, calculated_order)
    output["below_rop"] = (output["avg_daily_demand"] > 0) & (output["current_stock"] <= output["reorder_point"])
    output["days_of_cover"] = np.where(output["avg_daily_demand"] > 0, output["current_stock"] / output["avg_daily_demand"], np.nan)

    today = pd.Timestamp.today().normalize()
    output["days_to_nearest_expiry"] = (output["nearest_expiry_date"] - today).dt.days
    output["expiry_warning"] = output["days_to_nearest_expiry"].notna() & (output["days_to_nearest_expiry"] <= 60)

    # Sort back by class, then value, to make the output easy to scan.
    output = output.reset_index().sort_values(["abc", "xyz", "period_value"], ascending=[True, True, False])

    group_summary = (
        output.groupby("abc", dropna=False)
        .agg(sku_count=("product_id", "count"), period_value=("period_value", "sum"))
        .reset_index()
    )
    group_summary["value_share_pct"] = np.where(total_value > 0, group_summary["period_value"] / total_value * 100, 0)

    matrix = pd.crosstab(output.loc[output["xyz"].isin(["X", "Y", "Z"]), "abc"],
                         output.loc[output["xyz"].isin(["X", "Y", "Z"]), "xyz"])
    matrix = matrix.reindex(index=["A", "B", "C"], columns=["X", "Y", "Z"], fill_value=0)
    return output, group_summary, matrix


def make_policy_frame() -> pd.DataFrame:
    rows = []
    for code, p in DEFAULT_POLICIES.items():
        rows.append({
            "Ô": code,
            "Mức ưu tiên": p["priority"],
            "Tần suất rà soát": p["review"],
            "Số ngày giữa hai lần rà soát (ước tính)": p["review_days"],
            "Kiểm soát tồn kho": p["control"],
            "Chính sách bổ sung": p["replenishment"],
            "Lưu ý": p["note"],
        })
    return pd.DataFrame(rows)


def format_results_for_export(
    results: pd.DataFrame
) -> pd.DataFrame:

    # Các chỉ tiêu dùng chung cho mọi ngành
    cols = [
        "product_id",
        "product_name",
        "category",
        "abc",
        "xyz",
        "abc_xyz",
        "period_value",
        "value_share",
        "cumulative_value_share",
        "period_qty",
        "months_observed",
        "avg_monthly_demand",
        "std_monthly_demand",
        "cv",
        "current_stock",
        "lead_time_days",
        "service_level_pct",
        "safety_stock",
        "reorder_point",
        "target_stock_level",
        "suggested_order_qty",
        "days_of_cover",
        "below_rop"
    ]

    # Chỉ xuất trường quan trọng khi có dữ liệu đánh dấu
    if (
        "is_critical" in results.columns
        and results["is_critical"].fillna(False).any()
    ):
        cols.append("is_critical")

    # Chỉ xuất trường hạn sử dụng khi có dữ liệu thực tế
    has_expiry = (
        "nearest_expiry_date" in results.columns
        and results["nearest_expiry_date"].notna().any()
    )

    if has_expiry:
        cols.extend([
            "nearest_expiry_date",
            "days_to_nearest_expiry",
            "expiry_warning"
        ])

    return results[
        [col for col in cols if col in results.columns]
    ].copy()
def format_vi_number(value, decimals=0):
    """Định dạng số theo quy ước Việt Nam."""
    if pd.isna(value):
        return "—"

    number = float(value)

    if not np.isfinite(number):
        return "—"

    formatted = f"{number:,.{decimals}f}"

    return (
        formatted
        .replace(",", "_")
        .replace(".", ",")
        .replace("_", ".")
    )


def format_vi_percent(value, decimals=1):
    """Chuyển tỷ lệ thập phân thành phần trăm."""
    if pd.isna(value):
        return "—"

    return f"{format_vi_number(float(value) * 100, decimals)}%"


def format_compact_number(value):
    """Rút gọn giá trị lớn để hiển thị trong KPI."""
    number = float(value)

    if abs(number) >= 1_000_000_000:
        return f"{format_vi_number(number / 1_000_000_000, 2)} tỷ"

    if abs(number) >= 1_000_000:
        return f"{format_vi_number(number / 1_000_000, 2)} triệu"

    if abs(number) >= 1_000:
        return f"{format_vi_number(number / 1_000, 2)} nghìn"

    return format_vi_number(number)


# ------------------------------- AI helper --------------------------------

def get_openai_key_from_secrets() -> str:
    try:
        return str(st.secrets.get("OPENAI_API_KEY", "")).strip()
    except Exception:
        return ""


def run_ai_analysis(
    results: pd.DataFrame,
    matrix: pd.DataFrame,
    model: str,
    api_key: str,
    include_expiry: bool = False
) -> str:

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError(
            "Chưa cài thư viện openai. Chạy: pip install openai"
        ) from exc

    # Chỉ gửi các chỉ số vận hành cần thiết
    fields = [
        "product_id",
        "abc_xyz",
        "period_value",
        "value_share",
        "cv",
        "current_stock",
        "lead_time_days",
        "safety_stock",
        "reorder_point",
        "suggested_order_qty",
        "below_rop"
    ]

    # Chỉ gửi thông tin quan trọng nếu có mặt hàng được đánh dấu
    if (
        "is_critical" in results.columns
        and results["is_critical"].fillna(False).any()
    ):
        fields.append("is_critical")

    # Chỉ gửi cảnh báo hạn dùng khi dữ liệu thực sự có
    if include_expiry:
        fields.extend([
            "days_to_nearest_expiry",
            "expiry_warning"
        ])

    fields = [c for c in fields if c in results.columns]

    compact = results[fields].copy()

    compact = compact.sort_values(
        ["below_rop", "period_value"],
        ascending=[False, False]
    ).head(40)

    compact = compact.replace({np.nan: None})

    for col in ["period_value", "value_share", "cv"]:
        if col in compact.columns:
            compact[col] = compact[col].apply(
                lambda x: round(float(x), 4)
                if x is not None else None
            )

    priorities = [
        "SKU tại hoặc dưới điểm đặt hàng lại (ROP)",
        "SKU nhóm A có mức biến động nhu cầu cao"
    ]

    if "is_critical" in fields:
        priorities.append("Mặt hàng được đánh dấu quan trọng")

    if include_expiry:
        priorities.append("Mặt hàng có nguy cơ gần hạn sử dụng")

    payload = {
        "matrix_sku_counts": matrix.to_dict(),
        "top_40_skus": compact.to_dict(orient="records"),
        "analysis_method": (
            "ABC: Tổng giá trị tiêu thụ trong kỳ. "
            "XYZ: Hệ số biến thiên CV của nhu cầu theo tháng. "
            "SS và ROP: Tính theo công thức đã thiết lập trong ứng dụng. "
            "Các kết quả là dữ liệu đầu vào cố định, AI không được tự thay đổi."
        )
    }

    prompt = (
        "Bạn là chuyên gia phân tích quản trị tồn kho "
        "và lập kế hoạch cung ứng cho doanh nghiệp đa ngành.\n\n"

        "Hãy phân tích dữ liệu dưới đây bằng tiếng Việt, "
        "với cách trình bày ngắn gọn, rõ ràng và có tính ứng dụng.\n\n"

        "CÁC NGUYÊN TẮC:\n"
        "- Không tự tính lại hoặc thay đổi kết quả ABC–XYZ, SS và ROP.\n"
        "- Không tự tạo đơn đặt hàng hoặc quyết định mua hàng.\n"
        "- Phân biệt dữ kiện, nhận định và đề xuất.\n"
        "- Không suy diễn khi dữ liệu chưa đủ.\n"
        "- Không đề xuất ngừng kinh doanh chỉ dựa trên phân loại ABC–XYZ.\n"
        "- Nêu rõ giới hạn và giả định của dữ liệu.\n\n"

        "NỘI DUNG ƯU TIÊN:\n"
        + "\n".join(f"- {item}" for item in priorities)
        + "\n\n"

        "YÊU CẦU PHÂN TÍCH:\n"
        "1. Nêu tối đa 5 phát hiện quan trọng.\n"
        "2. Xác định các SKU cần ưu tiên kiểm soát.\n"
        "3. Đề xuất biện pháp quản lý theo 9 nhóm ABC–XYZ.\n"
        "4. Đánh giá nhu cầu bổ sung hàng dựa trên SS, ROP "
        "và lượng đặt hàng gợi ý.\n"
        "5. Nêu hạn chế và dữ liệu cần bổ sung.\n\n"

        "DỮ LIỆU PHÂN TÍCH:\n"
        + json.dumps(payload, ensure_ascii=False, default=str)
    )

    client = OpenAI(api_key=api_key)

    response = client.responses.create(
        model=model,
        input=prompt
    )

    return getattr(response, "output_text", "") or str(response)

# ---------------------------------- UI -------------------------------------
st.set_page_config(
    page_title="ABC–XYZ Inventory",
    page_icon="📦",
    layout="wide"
)

# Load application design
CSS_PATH = APP_DIR / "assets" / "style.css"

if CSS_PATH.exists():
    st.markdown(
        f"<style>{CSS_PATH.read_text(encoding='utf-8')}</style>",
        unsafe_allow_html=True
    )

st.title("📦 ABC–XYZ Inventory")

st.caption(
    "Phần mềm phân loại và kiểm soát hàng tồn kho "
    "dựa trên phương pháp ABC–XYZ."
)
with st.sidebar:
    st.header("1. Ngành hàng")

    industry_options = list(INDUSTRY_PROFILES.keys())

    industry_key = st.selectbox(
        "Chọn ngành hàng",
        options=industry_options,
        index=industry_options.index(DEFAULT_INDUSTRY),
        format_func=lambda key: INDUSTRY_PROFILES[key]["name"],
        key="industry_profile"
    )

    industry_profile = INDUSTRY_PROFILES[industry_key]
    feature_flags = industry_profile["features"]

    st.caption(industry_profile["description"])

    st.divider()
    st.header("2. Dữ liệu đầu vào")

    uploaded = st.file_uploader(
        "Tải dữ liệu Excel/CSV",
        type=["csv", "xlsx", "xls"]
    )

    sample_path = APP_DIR / industry_profile["sample_file"]

    if sample_path.is_file():
        st.download_button(
            "Tải dữ liệu mẫu",
            data=sample_path.read_bytes(),
            file_name=sample_path.name,
            mime="text/csv",
            use_container_width=True
        )
    else:
        st.warning("Chưa tìm thấy file dữ liệu mẫu của ngành này.")

    st.divider()
    st.header("3. Ngưỡng phân loại")

    abc_a_cutoff = st.number_input(
        "Điểm kết thúc tích lũy nhóm A (%)",
        min_value=50.0,
        max_value=80.0,
        value=70.0,
        step=1.0
    )

    abc_c_share = st.number_input(
        "Tỷ trọng mục tiêu nhóm C (%)",
        min_value=10.0,
        max_value=15.0,
        value=12.0,
        step=0.5
    )

    cv_x_cutoff = st.number_input(
        "Ngưỡng CV tối đa của X",
        min_value=0.10,
        max_value=2.00,
        value=0.50,
        step=0.05
    )

    cv_y_cutoff = st.number_input(
        "Ngưỡng CV tối đa của Y",
        min_value=0.20,
        max_value=3.00,
        value=1.00,
        step=0.05
    )

    if cv_y_cutoff <= cv_x_cutoff:
        st.error("Ngưỡng CV của Y phải lớn hơn ngưỡng CV của X.")

    st.caption(
        "X: CV < ngưỡng X · Y: ngưỡng X ≤ CV ≤ ngưỡng Y · Z: CV > ngưỡng Y"
    )

    st.divider()
    st.header("4. Mức dịch vụ mục tiêu")

    service_levels = {
        "A": st.selectbox(
            "Nhóm A", [99.0, 97.5, 95.0, 90.0],
            index=0, format_func=lambda x: f"{x:g}%"
        ),
        "B": st.selectbox(
            "Nhóm B", [97.5, 99.0, 95.0, 90.0],
            index=0, format_func=lambda x: f"{x:g}%"
        ),
        "C": st.selectbox(
            "Nhóm C", [95.0, 97.5, 90.0, 99.0],
            index=0, format_func=lambda x: f"{x:g}%"
        ),
    }

    st.caption(
        "Mặc định minh họa: A = 99%, B = 97,5%, C = 95%. "
        "Mức dịch vụ thực tế cần theo chính sách của đơn vị."
    )

# Load uploaded data or selected sample data.
try:
    if uploaded is not None:
        raw_df = read_input_file(uploaded)
        source_label = uploaded.name

    elif sample_path.is_file():
        raw_df = pd.read_csv(
            sample_path,
            encoding="utf-8-sig"
        )

        source_label = (
    f"Dữ liệu mẫu: {industry_profile['name']} (minh họa)"
)

    else:
        raw_df = None
        source_label = ""

except Exception as exc:
    st.error(f"Không đọc được tệp: {exc}")
    st.stop()

if raw_df is None:
    st.info(     "Tải tệp CSV/XLSX lên để bắt đầu, hoặc đặt "     "sample_inventory_data.csv / sample_pharma_data.csv cạnh app.py." )
    st.stop()

try:
    data = normalize_data(raw_df)
except Exception as exc:
    st.error(f"Lỗi dữ liệu: {exc}")
    st.stop()

available_months = sorted(data["month"].unique())
month_labels = [str(m) for m in available_months]
with st.sidebar:
    st.header("5. Kỳ phân tích")
    start_label = st.selectbox("Từ tháng", month_labels, index=0)
    end_label = st.selectbox("Đến tháng", month_labels, index=len(month_labels) - 1)

start_period = pd.Period(start_label, freq="M")
end_period = pd.Period(end_label, freq="M")
if start_period > end_period:
    st.error("Tháng bắt đầu phải trước hoặc bằng tháng kết thúc.")
    st.stop()
if cv_y_cutoff <= cv_x_cutoff:
    st.stop()

try:
    results, abc_summary, matrix = classify_inventory(
        data, start_period, end_period, abc_a_cutoff, abc_c_share, cv_x_cutoff, cv_y_cutoff, service_levels
    )
except Exception as exc:
    st.error(f"Không thể phân loại: {exc}")
    st.stop()

period_rows = data[(data["month"] >= start_period) & (data["month"] <= end_period)]
total_value = float(results["period_value"].sum())
total_skus = int(results["product_id"].nunique())
short_skus = int(results["below_rop"].sum())
not_classified = int((~results["xyz"].isin(["X", "Y", "Z"])).sum())
has_expiry_data = (
    feature_flags.get("expiry_management", False)
    and "nearest_expiry_date" in results.columns
    and results["nearest_expiry_date"].notna().any()
)

expiry_count = (
    int(results["expiry_warning"].sum())
    if has_expiry_data else 0
)

# Top-level information and period context.
st.caption(
    f"Nguồn: **{source_label}** · "
    f"Kỳ phân tích: **{start_period} đến {end_period}** · "
    f"Số bản ghi trong kỳ: **{format_vi_number(len(period_rows))}**"
)
if len(available_months) < 3:
    st.warning("Dữ liệu có dưới 3 tháng. Ứng dụng vẫn tính ABC nhưng chưa đủ cơ sở tính CV XYZ đáng tin cậy.")
if (results["months_observed"] < 3).any():
    st.warning(f"Có {not_classified} SKU thiếu ít nhất 3 tháng dữ liệu hoặc không phát sinh nhu cầu bình quân; các SKU này được ghi N/D và không đưa vào ma trận 9 ô.")

metric_cols = st.columns(5 if has_expiry_data else 4)

metric_cols[0].metric("Tổng SKU", f"{total_skus:,}")
metric_cols[1].metric(
    "Giá trị tiêu thụ",
    format_compact_number(total_value),
    help=f"Giá trị đầy đủ: {format_vi_number(total_value)}"
)
metric_cols[2].metric("SKU tại/dưới ROP", f"{short_skus:,}")
metric_cols[3].metric("SKU thiếu dữ liệu XYZ", f"{not_classified:,}")

if has_expiry_data:
    metric_cols[4].metric(
        "SKU hết hạn/gần hạn (≤60 ngày)",
        f"{expiry_count:,}"
    )

# Tabs keep the app navigable without hiding core results.
tab_labels = [
    "📊 Tổng quan & ma trận",
    "📦 Chi tiết SKU",
    "🧭 Chính sách & đặt hàng"
]

if feature_flags.get("expiry_management", False):
    tab_labels.append("📅 Hạn sử dụng")

tab_labels.extend([
    "🤖 Trợ lý AI",
    "📘 Hướng dẫn dữ liệu"
])

tabs = st.tabs(tab_labels)

tab_overview, tab_sku, tab_policy = tabs[:3]

if feature_flags.get("expiry_management", False):
    tab_expiry = tabs[3]
    tab_ai, tab_guide = tabs[4:]
else:
    tab_ai, tab_guide = tabs[3:]


with tab_overview:
    st.subheader("Ma trận ABC–XYZ 9 ô")
    st.caption(
        "Số SKU trong từng ô; SKU chưa đủ dữ liệu XYZ "
        "được theo dõi riêng, không ép vào X/Y/Z."
    )

    m1, m2 = st.columns([1, 1.6])

    # Cột trái: Ma trận ABC–XYZ
    with m1:
        st.dataframe(
            matrix,
            use_container_width=True
        )
        st.caption(
            "Hàng = ABC (A giá trị cao → C giá trị thấp); "
            "cột = XYZ (X ổn định → Z biến động mạnh)."
        )

    # Cột phải: Cơ cấu giá trị ABC
    with m2:
        if total_value > 0:
            summary_show = abc_summary.copy()

            summary_show["Nhóm"] = (
                summary_show["abc"]
                .map(ABC_LABELS)
                .fillna(summary_show["abc"])
            )

            summary_show["Tỷ trọng giá trị"] = (
                summary_show["value_share_pct"]
                .map(lambda x: f"{format_vi_number(x, 1)}%")
            )

            summary_display = summary_show[
                [
                    "Nhóm",
                    "sku_count",
                    "period_value",
                    "Tỷ trọng giá trị"
                ]
            ].rename(columns={
                "sku_count": "Số SKU",
                "period_value": "Giá trị tiêu thụ"
            })

            summary_display["Giá trị tiêu thụ"] = (
                summary_display["Giá trị tiêu thụ"]
                .map(format_vi_number)
            )

            st.dataframe(
                summary_display,
                hide_index=True,
                use_container_width=True
            )

        st.info(
            f"Ngưỡng đang dùng: A đến {abc_a_cutoff:.1f}% giá trị tích lũy; "
            f"C mục tiêu {abc_c_share:.1f}% "
            f"(ranh giới B/C = {100 - abc_c_share:.1f}%); "
            f"CV X < {cv_x_cutoff:.2f}; "
            f"CV Y ≤ {cv_y_cutoff:.2f}; "
            f"CV Z > {cv_y_cutoff:.2f}."
        )

    # Cơ cấu giá trị ABC
    st.subheader("Cơ cấu giá trị ABC")

    if not abc_summary.empty:
        chart_df = abc_summary.set_index("abc")[["period_value"]]
        st.bar_chart(
            chart_df,
            use_container_width=True
        )

    # Danh sách cảnh báo
    st.subheader("Các SKU cần chú ý trước")

    alert_mask = (
        results["below_rop"]
        | (
            (results["abc"] == "A")
            & (results["xyz"] == "Z")
        )
    )

    if has_expiry_data:
        alert_mask |= results["expiry_warning"]

    alerts = results[alert_mask].copy()

    if alerts.empty:
        st.success("Chưa phát hiện SKU cần chú ý.")

    else:
        display_cols = [
            "product_id",
            "product_name",
            "abc_xyz",
            "current_stock",
            "reorder_point",
            "suggested_order_qty",
            "is_critical"
        ]

        if has_expiry_data:
            display_cols.append("days_to_nearest_expiry")

        rename_map = {
            "product_id": "Mã SKU",
            "product_name": "Tên sản phẩm",
            "abc_xyz": "Nhóm ABC–XYZ",
            "current_stock": "Tồn hiện tại",
            "reorder_point": "Điểm đặt hàng lại",
            "suggested_order_qty": "SL đặt gợi ý",
            "days_to_nearest_expiry": "Số ngày đến hạn",
            "is_critical": "Mặt hàng quan trọng"
        }

        alerts_display = (
            alerts[display_cols]
            .rename(columns=rename_map)
            .copy()
        )

        # Định dạng số liệu trong bảng cảnh báo
        for col in [
            "Tồn hiện tại",
            "Điểm đặt hàng lại",
            "SL đặt gợi ý",
            "Số ngày đến hạn"
        ]:
            if col in alerts_display.columns:
                alerts_display[col] = (
                    alerts_display[col].map(
                        lambda x: format_vi_number(x)
                        if pd.notna(x) else "—"
                    )
                )

        st.dataframe(
            alerts_display,
            hide_index=True,
            use_container_width=True
        )

with tab_sku:
    st.subheader("Kết quả phân loại và chỉ số từng SKU")

    all_classes = ["Tất cả", "A", "B", "C"]

    selected_abc = st.selectbox(
        "Lọc theo nhóm ABC",
        all_classes,
        key="filter_abc"
    )

    selected_xyz = st.selectbox(
        "Lọc theo nhóm XYZ",
        ["Tất cả", "X", "Y", "Z", "N/D"],
        key="filter_xyz"
    )

    view = results.copy()

    if selected_abc != "Tất cả":
        view = view[view["abc"] == selected_abc]

    if selected_xyz != "Tất cả":
        view = view[view["xyz"] == selected_xyz]

    detail_cols = [
        "product_id", "product_name", "category",
        "abc", "xyz", "abc_xyz", "period_value",
        "value_share", "avg_monthly_demand",
        "std_monthly_demand", "cv", "current_stock",
        "safety_stock", "reorder_point",
        "suggested_order_qty", "days_of_cover",
        "is_critical"
    ]

    if has_expiry_data:
        detail_cols.extend([
            "days_to_nearest_expiry",
            "expiry_warning"
        ])

    display = view[detail_cols].copy()

    display = display.rename(columns={
        "product_id": "Mã SKU",
        "product_name": "Tên sản phẩm",
        "category": "Danh mục",
        "abc": "ABC",
        "xyz": "XYZ",
        "abc_xyz": "Nhóm ABC–XYZ",
        "period_value": "Giá trị tiêu thụ",
        "value_share": "Tỷ trọng giá trị",
        "avg_monthly_demand": "Nhu cầu TB/tháng",
        "std_monthly_demand": "Độ lệch chuẩn tháng",
        "cv": "CV",
        "current_stock": "Tồn hiện tại",
        "safety_stock": "Tồn kho an toàn",
        "reorder_point": "ROP",
        "suggested_order_qty": "SL đặt gợi ý",
        "days_of_cover": "Số ngày tồn đáp ứng",
        "is_critical": "Mặt hàng quan trọng",
        "days_to_nearest_expiry": "Số ngày đến hạn",
        "expiry_warning": "Cảnh báo hạn"
    })

    # 1. Định dạng các giá trị số nguyên
    for col in [
        "Giá trị tiêu thụ",
        "Tồn hiện tại",
        "Tồn kho an toàn",
        "ROP",
        "SL đặt gợi ý"
    ]:
        if col in display.columns:
            display[col] = display[col].map(format_vi_number)

    # 2. Chỉ định dạng Tỷ trọng giá trị thành phần trăm
    for col in ["Tỷ trọng giá trị"]:
        if col in display.columns:
            display[col] = display[col].map(format_vi_percent)

    # 3. Giữ CV dạng số thập phân, làm tròn 2 chữ số
    if "CV" in display.columns:
        display["CV"] = display["CV"].map(
            lambda x: format_vi_number(x, 2)
            if pd.notna(x) else "—"
        )

    # 4. Làm tròn số ngày tồn đáp ứng
    if "Số ngày tồn đáp ứng" in display.columns:
        display["Số ngày tồn đáp ứng"] = (
            display["Số ngày tồn đáp ứng"]
            .map(
                lambda x: format_vi_number(x)
                if pd.notna(x) else "—"
            )
        )

    # 5. Định dạng nhu cầu trung bình tháng
    if "Nhu cầu TB/tháng" in display.columns:
        display["Nhu cầu TB/tháng"] = (
            display["Nhu cầu TB/tháng"]
            .map(
                lambda x: format_vi_number(x, 1)
                if pd.notna(x) else "—"
            )
        )

    # 6. Định dạng độ lệch chuẩn tháng
    if "Độ lệch chuẩn tháng" in display.columns:
        display["Độ lệch chuẩn tháng"] = (
            display["Độ lệch chuẩn tháng"]
            .map(
                lambda x: format_vi_number(x, 2)
                if pd.notna(x) else "—"
            )
        )
    
    st.dataframe(
        display,
        hide_index=True,
        use_container_width=True
    )

    st.download_button(
        "Tải kết quả SKU dạng CSV",
        data=format_results_for_export(results).to_csv(
            index=False
        ).encode("utf-8-sig"),
        file_name="abc_xyz_inventory_results.csv",
        mime="text/csv"
    )

with tab_policy:
    st.subheader("Bảng chính sách tham khảo cho 9 ô")
    policy_df = make_policy_frame()
    st.dataframe(policy_df, hide_index=True, use_container_width=True)
    st.subheader("Tính tồn kho an toàn và đề xuất đặt hàng")
    st.latex(r"SS = z \times \sigma_{thang} \times \sqrt{\frac{LT}{30.4375}}")
    st.latex(r"ROP = \bar d_{ngay} \times LT + SS")
    st.latex(r"Q_{goi\_y} = \max(0, Muc\_ton\_muc\_tieu - Ton\_hien\_tai)\; (lam\_tron\_len\_theo\; MOQ)")
    st.markdown(
        "**Cách hiểu:** mức tồn mục tiêu = nhu cầu bình quân/ngày × (lead time + chu kỳ rà soát của ô ABC-XYZ) + tồn kho an toàn. "
        "SL đặt gợi ý được làm tròn lên bội số MOQ. Các con số là gợi ý tính toán, không phải lệnh mua hàng."
    )
    st.warning(
    "**Giới hạn quan trọng:** Dữ liệu đầu vào được tổng hợp theo tháng, "
    "nên độ lệch chuẩn nhu cầu ngày được xấp xỉ từ độ lệch chuẩn tháng. "
    "Công thức giả định nhu cầu ngày tương đối độc lập và thời gian cung ứng ổn định. "
    "Với mặt hàng có nhu cầu gián đoạn, mùa vụ mạnh, lead time biến động "
    "hoặc yêu cầu quản lý theo lô, cần bổ sung dữ liệu phù hợp "
    "và kiểm tra trước khi áp dụng vào vận hành."
)
    
    st.subheader("Danh sách đề xuất bổ sung")

    order_view = (
        results[results["suggested_order_qty"] > 0]
        .copy()
        .sort_values(
            ["below_rop", "period_value"],
            ascending=[False, False]
        )
    )

    if order_view.empty:
        st.info(
            "Không có SKU nào có lượng đặt gợi ý lớn hơn 0 "
            "theo cấu hình hiện tại."
        )

    else:
        order_cols = [
            "product_id",
            "product_name",
            "abc_xyz",
            "current_stock",
            "reorder_point",
            "target_stock_level",
            "suggested_order_qty",
            "min_order_qty",
            "lead_time_days",
            "is_critical"
        ]

        order_display = (
            order_view[order_cols]
            .rename(columns={
                "product_id": "Mã SKU",
                "product_name": "Tên sản phẩm",
                "abc_xyz": "Nhóm ABC–XYZ",
                "current_stock": "Tồn hiện tại",
                "reorder_point": "ROP",
                "target_stock_level": "Mức tồn mục tiêu",
                "suggested_order_qty": "SL đặt gợi ý",
                "min_order_qty": "MOQ",
                "lead_time_days": "Lead time (ngày)",
                "is_critical": "Mặt hàng quan trọng"
            })
            .copy()
        )

        # Định dạng số lượng và thời gian
        for col in [
            "Tồn hiện tại",
            "ROP",
            "Mức tồn mục tiêu",
            "SL đặt gợi ý",
            "MOQ",
            "Lead time (ngày)"
        ]:
            if col in order_display.columns:
                order_display[col] = (
                    order_display[col].map(format_vi_number)
                )

        st.dataframe(
            order_display,
            hide_index=True,
            use_container_width=True
        )
    # Excel export for results and policy reference.
    excel_buffer = io.BytesIO()
    try:
        with pd.ExcelWriter(excel_buffer, engine="xlsxwriter") as writer:
            format_results_for_export(results).to_excel(writer, sheet_name="Ket_qua_SKU", index=False)
            abc_summary.to_excel(writer, sheet_name="Tong_quan_ABC", index=False)
            matrix.to_excel(writer, sheet_name="Ma_tran_9_o")
            policy_df.to_excel(writer, sheet_name="Chinh_sach", index=False)
            workbook = writer.book
            header_fmt = workbook.add_format({"bold": True, "font_color": "white", "bg_color": "#145A75", "text_wrap": True, "valign": "vcenter"})
            num_fmt = workbook.add_format({"num_format": "#,##0.00"})
            for sheet_name, frame in [("Ket_qua_SKU", format_results_for_export(results)), ("Tong_quan_ABC", abc_summary), ("Chinh_sach", policy_df)]:
                ws = writer.sheets[sheet_name]
                ws.freeze_panes(1, 0)
                ws.autofilter(0, 0, len(frame), max(0, len(frame.columns) - 1))
                for col_idx, col_name in enumerate(frame.columns):
                    ws.write(0, col_idx, col_name, header_fmt)
                    width = min(max(len(str(col_name)) + 3, 13), 32)
                    ws.set_column(col_idx, col_idx, width)
                ws.set_row(0, 32)
    except Exception as exc:
        st.caption(f"Không tạo được tệp Excel trong môi trường hiện tại: {exc}. Bạn vẫn có thể tải CSV ở tab Chi tiết SKU.")
    else:
        st.download_button("Tải báo cáo tổng hợp Excel (.xlsx)", data=excel_buffer.getvalue(),
                           file_name="abc_xyz_inventory_report.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

if feature_flags.get("expiry_management", False):
    with tab_expiry:
        st.subheader("Theo dõi hạn sử dụng theo SKU")

        expiry_view = results[
            results["nearest_expiry_date"].notna()
        ].copy()

        if expiry_view.empty:
            st.info(
                "Chưa có dữ liệu hạn sử dụng. "
                "Bạn có thể bổ sung ngày hết hạn cho từng SKU "
                "thông qua cột nearest_expiry_date."
            )

            st.caption(
                "Ngày hết hạn sử dụng định dạng YYYY-MM-DD. "
                "SKU không có hạn sử dụng có thể để trống."
            )

        else:
            expiry_view["Tình trạng"] = np.select(
                [
                    expiry_view["days_to_nearest_expiry"] < 0,
                    expiry_view["days_to_nearest_expiry"] <= 60
                ],
                [
                    "Đã hết hạn",
                    "Sắp hết hạn (≤60 ngày)"
                ],
                default="Còn hạn (>60 ngày)"
            )

            expiry_view = expiry_view.sort_values(
                "days_to_nearest_expiry"
            )

            selected_status = st.selectbox(
                "Lọc theo tình trạng",
                [
                    "Tất cả",
                    "Đã hết hạn",
                    "Sắp hết hạn (≤60 ngày)",
                    "Còn hạn (>60 ngày)"
                ],
                key="expiry_status_filter"
            )

            if selected_status != "Tất cả":
                expiry_view = expiry_view[
                    expiry_view["Tình trạng"] == selected_status
                ]

            expiry_cols = [
                "product_id",
                "product_name",
                "category",
                "current_stock",
                "nearest_expiry_date",
                "days_to_nearest_expiry",
                "Tình trạng"
            ]

            expiry_display = expiry_view[expiry_cols].rename(
                columns={
                    "product_id": "Mã SKU",
                    "product_name": "Tên sản phẩm",
                    "category": "Danh mục",
                    "current_stock": "Tồn hiện tại",
                    "nearest_expiry_date": "Ngày hết hạn gần nhất",
                    "days_to_nearest_expiry": "Số ngày đến hạn"
                }
            )

            st.dataframe(
                expiry_display,
                hide_index=True,
                use_container_width=True
            )

            st.caption(
                "Ngưỡng cảnh báo sắp hết hạn hiện tại là 60 ngày. "
                "Chức năng đang theo dõi ngày hết hạn gần nhất ở cấp SKU, "
                "chưa quản lý chi tiết từng lô hàng."
            )
with tab_ai:
    st.subheader("AI hỗ trợ diễn giải và ưu tiên hành động")
    st.markdown(
        "AI **không tính lại** ABC/XYZ, không thay đổi kết quả thuật toán và không tạo đơn mua hàng. "
        "Các phép tính, phân nhóm và ROP/SS được thực hiện bằng Python; AI chỉ đọc phần tóm tắt vận hành để đưa ra nhận định."
    )
    secret_key = get_openai_key_from_secrets()
    env_key = os.getenv("OPENAI_API_KEY", "").strip()
    api_key_input = st.text_input("OpenAI API key (không bắt buộc nếu đã cấu hình trong môi trường)", value="", type="password",
                                  help="Khóa chỉ dùng trong phiên chạy này; nên ưu tiên cấu hình bằng biến môi trường hoặc Streamlit secrets.")
    ai_key = api_key_input.strip() or env_key or secret_key
    model_name = st.text_input("Tên model", value=os.getenv("OPENAI_MODEL", "gpt-6.3-astra"))
    consent = st.checkbox(
    "Tôi đồng ý gửi dữ liệu chỉ số tồn kho đã rút gọn "
    "(mã SKU, nhóm ABC–XYZ, giá trị, CV, tồn kho, lead time, "
    "SS, ROP và lượng đặt gợi ý; thông tin quan trọng/hạn dùng "
    "chỉ gửi khi có dữ liệu) tới OpenAI API để phân tích. "
    "Không gửi tên sản phẩm, khách hàng, nhà cung cấp "
    "hoặc thông tin cá nhân.",
    value=False
)
    if not ai_key:
        st.info("Chưa có API key. Ứng dụng vẫn chạy đầy đủ bằng bảng chính sách theo quy tắc; muốn dùng AI cần cung cấp API key và cài thư viện openai.")
    if st.button("Phân tích dữ liệu bằng AI", type="primary", disabled=(not ai_key or not consent)):
        with st.spinner("Đang gửi dữ liệu tổng hợp để phân tích..."):
            try:
                ai_text = run_ai_analysis(
    results,
    matrix,
    model_name.strip(),
    ai_key,
    include_expiry=has_expiry_data
)
                st.session_state["abc_xyz_ai_result"] = ai_text
            except Exception as exc:
                st.error(f"Không gọi được AI: {exc}")
    if st.session_state.get("abc_xyz_ai_result"):
        st.markdown(st.session_state["abc_xyz_ai_result"])
    st.caption("Lưu ý bảo mật: chỉ bật gửi AI khi bạn được phép chia sẻ dữ liệu tồn kho. Không đưa dữ liệu bệnh nhân, đơn thuốc cá nhân hoặc thông tin định danh vào tệp.")

with tab_guide:
    st.subheader("Cấu trúc dữ liệu đầu vào")
    st.markdown(
        "Mỗi dòng nên đại diện cho **một SKU trong một tháng**. Nếu tháng đó không bán, vẫn phải có dòng với `demand_qty = 0`. "
        "Nếu có nhiều giao dịch trong cùng tháng, ứng dụng sẽ cộng số lượng và cộng giá trị `số lượng × đơn giá`."
    )
    schema = pd.DataFrame([
    ["product_id", "Bắt buộc", "Mã SKU duy nhất, ví dụ SKU001"],
    ["product_name", "Khuyến nghị", "Tên sản phẩm hoặc hàng hóa"],
    ["category", "Khuyến nghị", "Nhóm hàng hoặc danh mục"],
    ["unit", "Khuyến nghị", "Cái, chiếc, hộp, kg, lít, mét, bộ..."],
    ["month", "Bắt buộc", "Tháng, định dạng YYYY-MM hoặc YYYY-MM-DD"],
    ["demand_qty", "Bắt buộc", "Số lượng nhu cầu trong tháng; tháng không phát sinh ghi 0"],
    ["unit_price", "Bắt buộc", "Đơn giá theo một đơn vị tiền tệ thống nhất trong toàn bộ tệp"],
    ["current_stock", "Khuyến nghị", "Tồn kho hiện tại tại thời điểm chụp dữ liệu"],
    ["lead_time_days", "Khuyến nghị", "Thời gian cung ứng tính bằng ngày"],
    ["min_order_qty", "Khuyến nghị", "Số lượng đặt hàng tối thiểu; nếu không có, mặc định 1"],
    ["shelf_life_days", "Tùy chọn", "Thời hạn sử dụng theo ngày, nếu ngành hàng áp dụng"],
    ["nearest_expiry_date", "Tùy chọn", "Ngày hết hạn gần nhất, nếu sản phẩm có hạn sử dụng"],
    ["is_critical", "Tùy chọn", "TRUE/FALSE; đánh dấu mặt hàng quan trọng theo chính sách đơn vị"],
], columns=["Tên cột", "Mức độ", "Ý nghĩa"])
    st.caption(
    "Các trường bắt buộc được dùng để thực hiện phân loại ABC–XYZ. "
    "Các trường còn lại được khuyến nghị hoặc tùy chọn tùy theo "
    "đặc điểm hàng hóa và dữ liệu quản lý của đơn vị."
)
    st.dataframe(schema, hide_index=True, use_container_width=True)
    st.subheader("Giải thích phương pháp")
    st.markdown(
        f"**ABC:** tổng giá trị tiêu thụ của SKU trong kỳ = Σ (số lượng tháng × đơn giá tháng). SKU được sắp xếp giảm dần theo giá trị. "
        f"Ngưỡng A hiện tại là {abc_a_cutoff:.1f}% tích lũy; ranh giới B/C là {100-abc_c_share:.1f}% tích lũy. "
        "Do một SKU không thể chia nhỏ, tỷ trọng giá trị thực tế của nhóm có thể vượt ngưỡng cấu hình. "
        "**XYZ:** CV = độ lệch chuẩn mẫu của nhu cầu theo tháng / nhu cầu bình quân tháng. "
        f"X: CV < {cv_x_cutoff:.2f}; Y: {cv_x_cutoff:.2f} ≤ CV ≤ {cv_y_cutoff:.2f}; Z: CV > {cv_y_cutoff:.2f}."
    )
    st.markdown(
        "**Cập nhật dữ liệu:** mỗi lần tải tệp mới lên hoặc thay tệp, Streamlit chạy lại toàn bộ phép tính với dữ liệu mới và ngưỡng hiện hành. "
        "Bản demo này chưa kết nối trực tiếp ERP/POS/WMS, chưa có lịch đồng bộ tự động và chưa lưu lịch sử thay đổi trong cơ sở dữ liệu."
    )
    st.info(
    "**Lưu ý về dữ liệu đặc thù:** "
    "Các trường hạn sử dụng và số lô chỉ cần cung cấp "
    "khi phù hợp với đặc điểm hàng hóa. "
    "Đối với sản phẩm có hạn sử dụng, muốn quản lý FEFO chính xác "
    "cần có dữ liệu theo từng lô hàng, không chỉ ngày hết hạn gần nhất."
)

st.divider()
st.caption("Phiên bản demo học thuật • Dữ liệu mẫu hoàn toàn giả lập • Vui lòng kiểm định công thức, ngưỡng, mức dịch vụ và quyền truy cập trước khi dùng trong vận hành thực tế.")
