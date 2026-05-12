import fdb
import os

# 1. Drayver va Baza sozlamalari
dll_path = r"C:\Program Files\FirebirdServer_9b6e7ae5\fbclient.dll"
fdb.load_api(dll_path)

db_config = {
    'dsn': '127.0.0.1:C:/ProgramData/F-Lab/GBS.Market/6/main.fdb',
    'user': 'SYSDBA',
    'password': 'masterkey',
    'charset': 'UTF8'
}


def show_detailed_clients():
    conn = None
    try:
        conn = fdb.connect(**db_config)
        cur = conn.cursor()

        # 1. Jadvaldagi barcha ustun nomlarini tekshirib olamiz
        cur.execute("SELECT * FROM CLIENTS")
        all_cols = [desc[0].upper() for desc in cur.description]

        # 2. Mavjud bo'lishi mumkin bo'lgan ustun nomlari variantlari
        # GBS versiyasiga qarab farq qilishi mumkin
        name_col = "NAME" if "NAME" in all_cols else "FIO"
        phone_col = next((c for c in ["PHONE", "TEL", "MOBILE"] if c in all_cols), None)
        card_col = next((c for c in ["CARD_NUMBER", "CARD", "DISCOUNT_CARD", "BARCODE"] if c in all_cols), None)

        # 3. SQL so'rovini bor ustunlarga qarab tuzamiz
        query_parts = ["UID", name_col]
        if phone_col: query_parts.append(phone_col)
        if card_col: query_parts.append(card_col)

        sql = f"SELECT {', '.join(query_parts)} FROM CLIENTS WHERE IS_DELETED = False"

        cur.execute(sql)
        rows = cur.fetchall()

        # 4. Natijani chiroyli formatda chiqarish
        print("\n" + "═" * 90)
        print(f"{'F.I.SH':<25} | {'TELEFON':<18} | {'KARTA RAQAMI'}")
        print("═" * 90)

        for row in rows:
            # Row indekslarini dinamik aniqlaymiz (UID har doim 0, Name har doim 1)
            name = row[1] if row[1] else "---"
            phone = row[2] if len(row) > 2 and row[2] else "Kiritilmagan"
            card = row[3] if len(row) > 3 and row[3] else "Karta yo'q"

            print(f"{str(name):<25} | {str(phone):<18} | {str(card)}")

        print("═" * 90)
        print(f"\n✅ Jami {len(rows)} ta kontakt topildi.")

    except Exception as e:
        print(f"❌ Xatolik yuz berdi: {e}")
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    show_detailed_clients()