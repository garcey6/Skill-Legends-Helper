"""核对公开百科快照，保留本地全文，生成供离线构筑引用的锚点表。"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

DATA = Path(__file__).resolve().parents[1] / "data"
URL = "https://arena.shangworlds.com/wiki.html"


class Articles(HTMLParser):
    def __init__(self):
        super().__init__()
        self.entries = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.current = {**attrs, "title": "", "text": [], "links": []}
        elif tag == "a" and self.current is not None:
            self.current["links"].append(attrs["href"])

    def handle_data(self, data):
        if self.current is not None and data.strip():
            self.current["text"].append(data.strip())
            if self.lasttag == "h3":
                self.current["title"] += data.strip()

    def handle_endtag(self, tag):
        if tag == "article":
            self.entries.append(self.current)
            self.current = None


def index_snapshot(raw, tags):
    parser = Articles()
    parser.feed(raw.decode("utf-8"))
    parser.close()
    entries = parser.entries
    names = set(tags)
    ids = {row["id"] for row in entries}
    mechanics = [row["id"] for row in entries if row["data-scope"] == "mechanics"]
    skills = {row["title"]: row["id"] for row in entries if row["data-scope"] == "skills"}
    if (len(entries) != len(ids) or len(ids) != 247 or len(mechanics) != 91
            or len(skills) != 156 or skills.keys() != names
            or any(not re.fullmatch("[a-z0-9-]+", key) for key in ids)
            or any(not row["title"] or "查看数值与联动" not in row["text"] for row in entries)):
        raise ValueError(f"百科结构、数量或技能名称变化，请人工核对。差异 {names ^ skills.keys()}")
    for row in entries:
        if row["data-scope"] == "skills" and set(row["data-tags"].split()) - {"counter"} != tags[row["title"]]:
            raise ValueError(f"技能流派不一致，请核对 {row['title']}")
    return entries, {"url": URL, "sha256": hashlib.sha256(raw).hexdigest(),
                     "mechanics": mechanics, "skills": skills}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    cards = json.loads((DATA / "cards.json").read_text("utf-8"))["cards"]
    schools = json.loads((DATA / "schools.json").read_text("utf-8"))["schools"]
    label = {s["id"]: f"tag-{s['faction_id']}" for s in schools}
    tags = {c["name"]: {label[sid] for sid in c["faction_ids"]} for c in cards}
    entries, index = index_snapshot(args.snapshot.read_bytes(), tags)
    for path, obj in [(args.snapshot.with_suffix(".json"), entries), (DATA / "wiki_index.json", index)]:
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n")
    print(f"已核对 {len(entries)} 条，技能 {len(index['skills'])} 条。")


if __name__ == "__main__":
    main()
