"""Turn one search response (one page) into CSV rows and brand-ad rows."""
from collections import Counter

COLUMNS = ["locality", "keyword", "position", "product", "brand", "sponsored", "price",
           "in stock", "units available", "store_id", "crawled_at"]
EXTRA = ["selling_price", "mrp", "page", "product_id", "pack_size"]  # kept in the DB, not in the deliverable CSV


def grid_products(resp: dict) -> list[dict]:
    """productResponse of every PRODUCT_GRID item, in screen order."""
    out = []
    for w in resp.get("layout") or []:
        if w.get("widgetId") != "PRODUCT_GRID":
            continue
        for item in w["data"]["resolver"]["data"]["items"]:
            out.append(item["productResponse"])
    return out


def is_sponsored(p: dict) -> bool:
    tags = (p.get("meta") or {}).get("tags") or []
    return any(t.get("type") == "SPONSORED" for t in tags)


def product_rows(resp, locality, keyword, page, start_pos, crawled_at) -> list[dict]:
    """start_pos = last position of the previous page (0 for page 0)."""
    rows = []
    for i, p in enumerate(grid_products(resp), start=start_pos + 1):
        pack = (p.get("productVariant") or {}).get("formattedPacksize", "")
        rows.append({
            "locality": locality,
            "keyword": keyword,
            "position": i,
            # pack size appended: pack sizes of one product have the same name
            "product": f'{p["product"]["name"]} ({pack})' if pack else p["product"]["name"],
            "brand": p["product"]["brand"],
            "sponsored": "yes" if is_sponsored(p) else "no",
            # price.sp is what the app shows; sponsored tiles leave the price block at 0, so fall back to sellingPrice
            "price": (p["price"]["sp"] or p["sellingPrice"]) / 100,
            "in stock": "no" if p["outOfStock"] else "yes",
            "units available": p.get("availableQuantity", ""),  # real stock, not the 1000 cart cap
            "store_id": p["storeId"],
            "crawled_at": crawled_at,
            "selling_price": p["sellingPrice"] / 100,
            "mrp": p["mrp"] / 100,
            "page": page,
            # variant id: pack sizes of one product share product.id but are separate tiles
            "product_id": (p.get("productVariant") or {}).get("id") or p["objectId"],
            "pack_size": pack,
        })
    return rows


def brand_ads(resp, locality, keyword, page) -> list[dict]:
    """Sponsored-brand banners above/inside the grid. Not counted in positions."""
    out = []
    for w in resp.get("layout") or []:
        if "SPONSORED_BRANDS" not in (w.get("widgetName") or ""):
            continue
        for ad in w["data"]["resolver"]["data"]["items"]:
            subtitle = "".join(s.get("text", "") for s in ad.get("subtitle") or [])
            prods = [x["data"]["product"] for x in ad.get("items") or [] if x.get("type") == "PRODUCT_ITEM"]
            names = [pr["name"] for pr in prods]
            brand = subtitle.replace("Sponsored by", "").strip()
            if brand.lower() in ("", "sponsored") and prods:  # some banners only say "Sponsored"
                brand = Counter(pr["brand"] for pr in prods).most_common(1)[0][0]
            out.append({"locality": locality, "keyword": keyword, "page": page,
                        "widget": w["widgetName"],
                        "brand": brand,
                        "products": " | ".join(names)})
    return out
