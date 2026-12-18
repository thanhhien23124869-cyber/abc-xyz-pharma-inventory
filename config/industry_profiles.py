"""
Industry profiles for ABC-XYZ Inventory.

Each profile controls which industry-specific
features are available in the application.
"""

INDUSTRY_PROFILES = {
    "general": {
        "name": "Quản lý tồn kho tổng quát",

        "description": (
            "Phù hợp với doanh nghiệp thương mại, "
            "bán lẻ, sản xuất và phân phối."
        ),

        "sample_file": "sample_inventory_data.csv",

        "features": {
            "expiry_management": False,
            "batch_management": False,
            "critical_item_management": True,
        },
    },

    "pharma": {
        "name": "Quản lý tồn kho dược phẩm",

        "description": (
            "Hỗ trợ quản lý tồn kho dược phẩm "
            "và cảnh báo hạn sử dụng."
        ),

        "sample_file": "sample_pharma_data.csv",

        "features": {
            "expiry_management": True,
            "batch_management": False,
            "critical_item_management": True,
        },
    },
}

DEFAULT_INDUSTRY = "general"
