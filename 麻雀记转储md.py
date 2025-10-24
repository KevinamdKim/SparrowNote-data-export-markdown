import os
import re
import json
import time
import html
import sqlite3
from datetime import datetime
from typing import Optional, Tuple, Any, Dict, List

# 依赖:
# pip install html2text beautifulsoup4 pywin32 (Windows 可选, 用于设置创建时间)
try:
    import html2text
except ImportError:
    raise SystemExit("缺少依赖: html2text，请先执行: pip install html2text")

try:
    from bs4 import BeautifulSoup
except ImportError:
    raise SystemExit("缺少依赖: beautifulsoup4，请先执行: pip install beautifulsoup4")


def ensure_dir(path: str) -> None:
    if not os.path.exists(path):
        os.makedirs(path, exist_ok=True)


def sanitize_filename(name: str, max_len: int = 80) -> str:
    """
    清理文件名：仅替换非法字符，保留中英文与其它合法字符。
    Windows 非法字符: \ / : * ? " < > |
    """
    if not name:
        return "未命名"
    # 去除控制字符
    name = "".join(ch for ch in name if ch >= " " and ch not in "\x7f")
    # 替换 Windows 非法字符
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    name = name.strip().strip(".")
    if not name:
        name = "未命名"
    if len(name) > max_len:
        name = name[:max_len].strip()
    return name or "未命名"


def first_line_text_from_html(html_content: str, fallback_len: int = 20) -> str:
    try:
        unescaped = html.unescape(html_content or "")
        soup = BeautifulSoup(unescaped, "html.parser")
        text = soup.get_text(separator="\n").strip()
        if not text:
            return "未命名"
        first_line = text.split("\n", 1)[0].strip()
        if not first_line:
            return "未命名"
        return first_line[:fallback_len]
    except Exception:
        return "未命名"


def html_to_md(html_content: str) -> str:
    h = html2text.HTML2Text()
    h.ignore_links = False
    h.ignore_images = False
    h.body_width = 0  # 不换行
    return h.handle(html_content or "")


def ts_to_epoch_seconds(ts_val: Optional[float]) -> Optional[int]:
    """
    将可能为毫秒或秒的时间戳转换为秒级 epoch int。
    """
    if ts_val is None:
        return None
    try:
        ts = float(ts_val)
    except Exception:
        return None
    # 13位毫秒
    if ts > 1e12:
        ts = ts / 1000.0
    # 10位秒
    return int(ts)


def epoch_to_str(ts_seconds: Optional[int]) -> str:
    if ts_seconds is None:
        return ""
    try:
        return datetime.fromtimestamp(ts_seconds).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ""


def set_file_times(path: str, create_ts: Optional[int], update_ts: Optional[int]) -> None:
    """
    设置文件访问/修改时间为 update_ts（若无则 create_ts）。
    Windows 下尽力设置创建时间（需要 pywin32）。
    """
    target_ts = update_ts or create_ts
    if target_ts:
        try:
            os.utime(path, (target_ts, target_ts))
        except Exception as e:
            print(f"设置 mtime/atime 失败: {path}: {e}")

    if os.name == "nt" and create_ts:
        try:
            import win32file
            import pywintypes

            handle = win32file.CreateFile(
                path,
                win32file.GENERIC_WRITE,
                0,
                None,
                win32file.OPEN_EXISTING,
                0,
                None,
            )
            create_time_pyw = pywintypes.Time(datetime.fromtimestamp(create_ts))
            update_time_pyw = pywintypes.Time(
                datetime.fromtimestamp(update_ts) if update_ts else datetime.fromtimestamp(create_ts)
            )
            win32file.SetFileTime(handle, create_time_pyw, None, update_time_pyw)
            handle.close()
        except Exception as e:
            print(f"设置 Windows 创建时间失败: {path}: {e}")


def unique_path(base_dir: str, filename_no_ext: str, ext: str = ".md") -> str:
    """
    在 base_dir 下生成唯一文件路径，避免覆盖。
    """
    ensure_dir(base_dir)
    base = os.path.join(base_dir, f"{filename_no_ext}{ext}")
    if not os.path.exists(base):
        return base
    counter = 1
    while True:
        candidate = os.path.join(base_dir, f"{filename_no_ext}_{counter}{ext}")
        if not os.path.exists(candidate):
            return candidate
        counter += 1


def write_md(path: str, content: str, create_ts: Optional[int], update_ts: Optional[int]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    set_file_times(path, create_ts, update_ts)


def export_cards_type_0(conn: sqlite3.Connection, out_dir: str) -> List[Dict[str, Any]]:
    """
    图文：CARD.type = 0，导出为 Markdown 到 ./麻雀记/图文
    保留标题为 H1，内容从 HTML 转 MD。文件时间来源于 create_time/update_time。
    """
    print("导出 图文 (CARD.type=0)...")
    export_dir = os.path.join(out_dir, "图文")
    ensure_dir(export_dir)

    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, title, content, create_time, update_time
        FROM card
        WHERE type = 0 AND IFNULL(IS_INTERNAL,0) = 0 AND IFNULL(CARD_STATUS,0) = 0
        """
    )
    rows = cursor.fetchall()

    results = []
    for row in rows:
        card_id, title, content, create_ms, update_ms = row
        create_ts = ts_to_epoch_seconds(create_ms)
        update_ts = ts_to_epoch_seconds(update_ms)

        title_text = (title or "").strip()
        if not title_text:
            # 从内容中提取首行作为文件名基础
            title_text = first_line_text_from_html(content or "", 20)

        filename_base = sanitize_filename(title_text if title_text else "未命名", max_len=80)
        file_path = unique_path(export_dir, filename_base, ".md")

        # 构造 Markdown 内容
        md_body = html_to_md(content or "")
        md_title = (title or "").strip()
        md_parts = []
        if md_title:
            md_parts.append(f"# {md_title}\n")
        md_parts.append(md_body)
        md_content = "\n".join(md_parts).strip() + "\n"

        write_md(file_path, md_content, create_ts, update_ts)

        result = {
            "id": card_id,
            "title": title or "",
            "create_time": epoch_to_str(create_ts),
            "update_time": epoch_to_str(update_ts),
            "file": os.path.abspath(file_path),
            "content_markdown": md_content,
        }
        results.append(result)
        print(f"已导出 图文: {file_path}")
    return results


def export_cards_type_11_checklist(conn: sqlite3.Connection, out_dir: str) -> List[Dict[str, Any]]:
    """
    清单：CARD.type = 11
    - 标题来自 CARD.TITLE
    - 通过 CARD.ID 的 uuid 值去 TO_DO_CARD.RELATIVEID 匹配
    - 把匹配到的 ITEMNAME 作为清单项
    - 文件名格式: 清单-TITLE值.md
    """
    print("导出 清单 (CARD.type=11)...")
    export_dir = os.path.join(out_dir, "清单")
    ensure_dir(export_dir)

    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, title, create_time, update_time
        FROM card
        WHERE type = 11 AND IFNULL(IS_INTERNAL,0) = 0 AND IFNULL(CARD_STATUS,0) = 0
        """
    )
    rows = cursor.fetchall()

    results = []
    # 预编译 items 查询
    get_items_sql = "SELECT ITEMNAME FROM TO_DO_CARD WHERE RELATIVEID = ?"

    for row in rows:
        card_id, title, create_ms, update_ms = row
        create_ts = ts_to_epoch_seconds(create_ms)
        update_ts = ts_to_epoch_seconds(update_ms)

        title_text = (title or "").strip() or "未命名清单"

        # 获取清单项
        cursor.execute(get_items_sql, (card_id,))
        items_rows = cursor.fetchall()
        items = [(r[0] or "").strip() for r in items_rows if (r and r[0] and str(r[0]).strip())]

        # 构造 MD
        md_lines = [f"# {title_text}", ""]
        if items:
            for it in items:
                # 使用普通项目符号或任务列表皆可，这里用普通列表
                md_lines.append(f"- {it}")
        else:
            md_lines.append("_（无清单项）_")
        md_lines.append("")  # 结尾空行
        md_content = "\n".join(md_lines)

        filename_base = sanitize_filename(f"清单-{title_text}", max_len=80)
        file_path = unique_path(export_dir, filename_base, ".md")
        write_md(file_path, md_content, create_ts, update_ts)

        result = {
            "id": card_id,
            "title": title_text,
            "items": items,
            "create_time": epoch_to_str(create_ts),
            "update_time": epoch_to_str(update_ts),
            "file": os.path.abspath(file_path),
            "content_markdown": md_content,
        }
        results.append(result)
        print(f"已导出 清单: {file_path}")
    return results


def export_accounts(conn: sqlite3.Connection, out_dir: str) -> List[Dict[str, Any]]:
    """
    账户：ACCOUNT_CARD -> ACCOUNTNAME, ACCOUNTACCOUNT, ACCOUNTPASSWORD
    输出到 ./麻雀记/账户，每条一文件，文件名: 账户-ACCOUNTNAME
    """
    print("导出 账户 (ACCOUNT_CARD)...")
    export_dir = os.path.join(out_dir, "账户")
    ensure_dir(export_dir)

    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT ACCOUNTNAME, ACCOUNTACCOUNT, ACCOUNTPASSWORD
        FROM ACCOUNT_CARD
        """
    )
    rows = cursor.fetchall()

    results = []
    for row in rows:
        name, account, password = row
        name_text = (name or "").strip() or "未命名账户"

        md_lines = [
            f"# {name_text}",
            "",
            f"- 账号: {account or ''}",
            f"- 密码: {password or ''}",
            "",
        ]
        md_content = "\n".join(md_lines)
        filename_base = sanitize_filename(f"账户-{name_text}", max_len=80)
        file_path = unique_path(export_dir, filename_base, ".md")

        # 账户表未提供时间戳，使用当前时间
        now_ts = int(time.time())
        write_md(file_path, md_content, now_ts, now_ts)

        result = {
            "account_name": name or "",
            "account": account or "",
            "password": password or "",
            "file": os.path.abspath(file_path),
            "content_markdown": md_content,
        }
        results.append(result)
        print(f"已导出 账户: {file_path}")
    return results


def export_days(conn: sqlite3.Connection, out_dir: str) -> List[Dict[str, Any]]:
    """
    日子：DAY_CARD -> DAYEVENT, DAYDATE(时间戳转为真实时间)
    输出到 ./麻雀记/日子，每条一文件，文件名: 日子-YYYY-MM-DD-事件摘要
    """
    print("导出 日子 (DAY_CARD)...")
    export_dir = os.path.join(out_dir, "日子")
    ensure_dir(export_dir)

    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT DAYEVENT, DAYDATE
        FROM DAY_CARD
        """
    )
    rows = cursor.fetchall()

    results = []
    for row in rows:
        event, day_ts_raw = row
        event_text = (event or "").strip()
        ts_seconds = ts_to_epoch_seconds(day_ts_raw)
        date_str = epoch_to_str(ts_seconds) if ts_seconds else ""

        # 文件命名：日期-事件前20字
        date_for_name = date_str.split(" ")[0] if date_str else "未知日期"
        event_for_name = event_text[:20] if event_text else "未命名"
        filename_base = sanitize_filename(f"日子-{date_for_name}-{event_for_name}", max_len=80)
        file_path = unique_path(export_dir, filename_base, ".md")

        md_lines = [
            f"# {event_text or '日子'}",
            "",
            f"- 日期: {date_str}",
            "",
        ]
        md_content = "\n".join(md_lines)

        # 文件时间取 DAYDATE
        write_md(file_path, md_content, ts_seconds, ts_seconds)

        result = {
            "event": event_text,
            "date": date_str,
            "file": os.path.abspath(file_path),
            "content_markdown": md_content,
        }
        results.append(result)
        print(f"已导出 日子: {file_path}")
    return results


def export_questions(conn: sqlite3.Connection, out_dir: str) -> List[Dict[str, Any]]:
    """
    三省：QUESTION_CARD -> QUESTION, ANSWER
    输出到 ./麻雀记/三省，每条一文件，文件名: 三省-QUESTION
    """
    print("导出 三省 (QUESTION_CARD)...")
    export_dir = os.path.join(out_dir, "三省")
    ensure_dir(export_dir)

    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT QUESTION, ANSWER
        FROM QUESTION_CARD
        """
    )
    rows = cursor.fetchall()

    results = []
    for row in rows:
        question, answer = row
        question_text = (question or "").strip() or "未命名问题"

        md_lines = [
            f"# {question_text}",
            "",
            "## 回答",
            "",
            (answer or "").strip(),
            "",
        ]
        md_content = "\n".join(md_lines)

        filename_base = sanitize_filename(f"三省-{question_text}", max_len=80)
        file_path = unique_path(export_dir, filename_base, ".md")

        # 无时间戳，使用当前时间
        now_ts = int(time.time())
        write_md(file_path, md_content, now_ts, now_ts)

        result = {
            "question": question or "",
            "answer": answer or "",
            "file": os.path.abspath(file_path),
            "content_markdown": md_content,
        }
        results.append(result)
        print(f"已导出 三省: {file_path}")
    return results


def main():
    # 数据库路径
    db_path = "./sparrow.db"
    print(f"数据库路径: {db_path}")
    db_path = db_path.strip().strip('"').strip("'")

    # 输出根目录
    root_out = os.path.join(".", "麻雀记")
    ensure_dir(root_out)

    conn = None
    all_export: Dict[str, Any] = {
        "meta": {
            "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "db_path": os.path.abspath(db_path),
        },
        "图文": [],
        "清单": [],
        "账户": [],
        "日子": [],
        "三省": [],
    }

    try:
        conn = sqlite3.connect(db_path)
        # 提高查询性能
        conn.row_factory = None

        # 1) 图文 (type=0) -> ./麻雀记/图文
        all_export["图文"] = export_cards_type_0(conn, root_out)

        # 2) 清单 (type=11) -> ./麻雀记/清单
        all_export["清单"] = export_cards_type_11_checklist(conn, root_out)

        # 3) 账户 -> ./麻雀记/账户
        all_export["账户"] = export_accounts(conn, root_out)

        # 4) 日子 -> ./麻雀记/日子
        all_export["日子"] = export_days(conn, root_out)

        # 5) 三省 -> ./麻雀记/三省
        all_export["三省"] = export_questions(conn, root_out)

        # 总 JSON 写入
        json_path = os.path.join(root_out, "导出汇总.json")
        with open(json_path, "w", encoding="utf-8") as jf:
            json.dump(all_export, jf, ensure_ascii=False, indent=2)
        print(f"已保存汇总 JSON: {os.path.abspath(json_path)}")

    except sqlite3.Error as e:
        print(f"数据库错误: {e}")
    except Exception as e:
        print(f"处理过程中出错: {e}")
    finally:
        if conn:
            conn.close()

    input("按任意键退出...")


if __name__ == "__main__":
    main()