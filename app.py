import pyodbc
from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__, static_folder=".", static_url_path="")

DB_CONFIG = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=DESKTOP-1ELUU53\\SQLEXPRESS;"
    "DATABASE=نظام_الطلبات;"
    "Trusted_Connection=yes;"
)


def get_connection():
    return pyodbc.connect(DB_CONFIG)


def detect_product_price_column(cursor):
    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME = N'المنتجات'
        """
    )
    cols = {row[0] for row in cursor.fetchall()}
    if "السعر" in cols:
        return "السعر"
    if "سعر_البيع" in cols:
        return "سعر_البيع"
    return None


@app.route("/")
def home():
    return send_from_directory(".", "index.html")


@app.route("/api/products", methods=["GET"])
def list_products():
    try:
        conn = get_connection()
        cursor = conn.cursor()
        price_col = detect_product_price_column(cursor)

        if price_col:
            cursor.execute(
                f"""
                SELECT رقم_المنتج, اسم_المنتج, {price_col}
                FROM المنتجات
                ORDER BY رقم_المنتج DESC
                """
            )
            rows = cursor.fetchall()
            products = [
                {
                    "product_id": r[0],
                    "name": r[1],
                    "price": float(r[2] or 0),
                }
                for r in rows
            ]
        else:
            cursor.execute(
                """
                SELECT رقم_المنتج, اسم_المنتج
                FROM المنتجات
                ORDER BY رقم_المنتج DESC
                """
            )
            rows = cursor.fetchall()
            products = [
                {
                    "product_id": r[0],
                    "name": r[1],
                    "price": 0.0,
                }
                for r in rows
            ]

        cursor.close()
        conn.close()
        return jsonify({"ok": True, "products": products})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/products", methods=["POST"])
def create_product():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    try:
        price = float(data.get("price"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "السعر يجب أن يكون رقمًا صحيحًا."}), 400

    if not name or price < 0:
        return jsonify({"ok": False, "error": "اسم المنتج والسعر مطلوبان."}), 400

    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT TOP 1 رقم_المنتج FROM المنتجات WHERE LTRIM(RTRIM(اسم_المنتج)) = ?",
            (name,),
        )
        if cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({"ok": False, "error": "هذا المنتج موجود مسبقًا."}), 409

        price_col = detect_product_price_column(cursor)
        if price_col:
            cursor.execute(
                f"""
                INSERT INTO المنتجات (اسم_المنتج, {price_col})
                OUTPUT INSERTED.رقم_المنتج
                VALUES (?, ?)
                """,
                (name, price),
            )
        else:
            cursor.execute(
                """
                INSERT INTO المنتجات (اسم_المنتج)
                OUTPUT INSERTED.رقم_المنتج
                VALUES (?)
                """,
                (name,),
            )

        product_id = cursor.fetchone()[0]
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"ok": True, "product_id": product_id, "name": name, "price": price})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/products/<int:product_id>", methods=["PATCH"])
def update_product(product_id):
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    try:
        price = float(data.get("price"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "السعر يجب أن يكون رقمًا صحيحًا."}), 400

    if not name or price < 0:
        return jsonify({"ok": False, "error": "اسم المنتج والسعر مطلوبان."}), 400

    try:
        conn = get_connection()
        cursor = conn.cursor()
        price_col = detect_product_price_column(cursor)

        if price_col:
            cursor.execute(
                f"""
                UPDATE المنتجات
                SET اسم_المنتج = ?, {price_col} = ?
                WHERE رقم_المنتج = ?
                """,
                (name, price, product_id),
            )
        else:
            cursor.execute(
                """
                UPDATE المنتجات
                SET اسم_المنتج = ?
                WHERE رقم_المنتج = ?
                """,
                (name, product_id),
            )

        if cursor.rowcount == 0:
            conn.rollback()
            cursor.close()
            conn.close()
            return jsonify({"ok": False, "error": "المنتج غير موجود."}), 404

        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"ok": True, "product_id": product_id, "name": name, "price": price})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/orders", methods=["GET"])
def list_orders():
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT
                o.رقم_الطلب,
                c.اسم_الزبون,
                c.رقم_الهاتف,
                o.الحالة,
                COALESCE(SUM(d.الكمية * d.سعر_البيع), 0) AS الإجمالي
            FROM الطلبات o
            INNER JOIN الزبائن c ON c.رقم_زبون = o.رقم_الزبون
            LEFT JOIN تفاصيل_الطلب d ON d.رقم_الطلب = o.رقم_الطلب
            GROUP BY o.رقم_الطلب, c.اسم_الزبون, c.رقم_الهاتف, o.الحالة
            ORDER BY o.رقم_الطلب DESC
            """
            .replace("c.رقم_زبون", "c.رقم_الزبون")
        )
        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        orders = [
            {
                "order_id": r[0],
                "customer_name": r[1],
                "phone": r[2],
                "status": r[3],
                "total": float(r[4]),
            }
            for r in rows
        ]
        return jsonify({"ok": True, "orders": orders})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/orders/<int:order_id>/items", methods=["GET"])
def order_items(order_id):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT
                p.اسم_المنتج,
                d.الكمية,
                d.سعر_البيع,
                (d.الكمية * d.سعر_البيع) AS الإجمالي
            FROM تفاصيل_الطلب d
            INNER JOIN المنتجات p ON p.رقم_المنتج = d.رقم_المنتج
            WHERE d.رقم_الطلب = ?
            """,
            (order_id,),
        )
        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        items = [
            {
                "name": r[0],
                "qty": int(r[1]),
                "price": float(r[2]),
                "total": float(r[3]),
            }
            for r in rows
        ]
        return jsonify({"ok": True, "items": items})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/orders/<int:order_id>/status", methods=["PATCH"])
def update_order_status(order_id):
    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip()
    if not new_status:
        return jsonify({"ok": False, "error": "الحالة مطلوبة."}), 400

    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE الطلبات SET الحالة = ? WHERE رقم_الطلب = ?",
            (new_status, order_id),
        )
        if cursor.rowcount == 0:
            conn.rollback()
            cursor.close()
            conn.close()
            return jsonify({"ok": False, "error": "الطلب غير موجود."}), 404
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"ok": True, "order_id": order_id, "status": new_status})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


def insert_product_auto(cursor, product_name, price):
    price_col = detect_product_price_column(cursor)
    if price_col:
        cursor.execute(
            f"""
            INSERT INTO المنتجات (اسم_المنتج, {price_col})
            OUTPUT INSERTED.رقم_المنتج
            VALUES (?, ?)
            """,
            (product_name, price),
        )
    else:
        cursor.execute(
            """
            INSERT INTO المنتجات (اسم_المنتج)
            OUTPUT INSERTED.رقم_المنتج
            VALUES (?)
            """,
            (product_name,),
        )
    return cursor.fetchone()[0]


@app.route("/api/orders", methods=["POST"])
def create_order():
    data = request.get_json(silent=True) or {}
    customer = (data.get("customer") or "").strip()
    status = (data.get("status") or "جديد").strip()
    items = data.get("items") or []

    if not customer or not items:
        return jsonify({"ok": False, "error": "الزبون والمنتجات مطلوبة."}), 400

    total = sum(float(i["price"]) * int(i["qty"]) for i in items)
    conn = None

    try:
        conn = get_connection()
        cursor = conn.cursor()

        parts = [p.strip() for p in customer.split("-")]
        name_part = parts[0] if parts else customer
        phone_part = parts[-1] if len(parts) > 1 else customer

        cursor.execute(
            """
            SELECT TOP 1 رقم_الزبون
            FROM الزبائن
            WHERE رقم_الهاتف = ?
               OR رقم_الهاتف = ?
               OR اسم_الزبون = ?
               OR اسم_الزبون = ?
               OR (اسم_الزبون + ' - ' + رقم_الهاتف) = ?
            """,
            (customer, phone_part, customer, name_part, customer),
        )
        cust_row = cursor.fetchone()

        if cust_row:
            customer_id = cust_row[0]
        else:
            cursor.execute(
                """
                INSERT INTO الزبائن (اسم_الزبون, رقم_الهاتف)
                OUTPUT INSERTED.رقم_الزبون
                VALUES (?, ?)
                """,
                (name_part, phone_part),
            )
            customer_id = cursor.fetchone()[0]

        cursor.execute(
            """
            INSERT INTO الطلبات (رقم_الزبون, الحالة)
            OUTPUT INSERTED.رقم_الطلب
            VALUES (?, ?)
            """,
            (customer_id, status),
        )
        order_id = cursor.fetchone()[0]

        for item in items:
            product_name = str(item["name"]).strip()
            qty = int(item["qty"])
            price = float(item["price"])

            cursor.execute(
                """
                SELECT TOP 1 رقم_المنتج
                FROM المنتجات
                WHERE LTRIM(RTRIM(اسم_المنتج)) = ?
                   OR REPLACE(REPLACE(اسم_المنتج, N'أ', N'ا'), N'إ', N'ا') =
                      REPLACE(REPLACE(?, N'أ', N'ا'), N'إ', N'ا')
                """,
                (product_name, product_name),
            )
            prod_row = cursor.fetchone()

            if prod_row:
                product_id = prod_row[0]
            else:
                product_id = insert_product_auto(cursor, product_name, price)

            cursor.execute(
                """
                INSERT INTO تفاصيل_الطلب (رقم_الطلب, رقم_المنتج, الكمية, سعر_البيع)
                VALUES (?, ?, ?, ?)
                """,
                (order_id, product_id, qty, price),
            )

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({"ok": True, "order_id": order_id, "total": total})
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        return jsonify({"ok": False, "error": str(exc)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)