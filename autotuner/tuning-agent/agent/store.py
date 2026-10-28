"""持久化知识库（SQLite）与内容寻址存储（CAS）。

知识库跨运行、跨内核保存全部经验：调优目标、每次测量、历史导入、推荐和构建观察。
这是智能体“持续学习”的数据基础：新的搜索从这里热启动，shim 从这里查询推荐。
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from .spec import sha256_file

SCHEMA = """
CREATE TABLE IF NOT EXISTS targets(
  fingerprint TEXT PRIMARY KEY, kernel TEXT, input_sha TEXT, toolchain_fp TEXT,
  source TEXT, status TEXT, features TEXT, first_seen REAL, last_seen REAL, note TEXT);
CREATE TABLE IF NOT EXISTS trials(
  id INTEGER PRIMARY KEY AUTOINCREMENT, fingerprint TEXT, kernel TEXT, config_key TEXT,
  config TEXT, origin TEXT, phase TEXT, status TEXT, profile TEXT, rounds INTEGER,
  cubin_sha TEXT, geomean REAL, rows TEXT, accuracy TEXT, resources TEXT, stages TEXT,
  compile_seconds REAL, evaluator_fp TEXT, report TEXT, error TEXT, identical_to TEXT,
  created REAL);
CREATE INDEX IF NOT EXISTS trials_lookup ON trials(fingerprint, profile, config_key);
CREATE INDEX IF NOT EXISTS trials_cubin ON trials(fingerprint, profile, cubin_sha);
CREATE TABLE IF NOT EXISTS history(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run TEXT, trial TEXT, kernel TEXT, input_stage TEXT,
  input_sha TEXT, toolchain_fp TEXT, profile TEXT, config TEXT, representable INTEGER,
  status TEXT, geomean REAL, per_workload TEXT, cubin_sha TEXT, evaluator_sha TEXT,
  UNIQUE(run, trial));
CREATE TABLE IF NOT EXISTS recommendations(
  fingerprint TEXT PRIMARY KEY, kernel TEXT, status TEXT, config TEXT, flags TEXT,
  stage_rules TEXT, cubin_sha TEXT, baseline_cubin_sha TEXT, evaluator_fp TEXT,
  toolchain_fp TEXT, evidence TEXT, report TEXT, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS observations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, time REAL, tool TEXT, argv TEXT, input_sha TEXT,
  kernel TEXT, action TEXT, detail TEXT);
"""

JSON_COLUMNS = {"features", "config", "rows", "accuracy", "resources", "stages", "flags",
                "stage_rules", "evidence", "per_workload", "argv"}
FEASIBLE = ("passed", "duplicate")
INFEASIBLE = ("infeasible", "compile_failed")


class KB:
    def __init__(self, state_dir):
        self.state = Path(state_dir)
        self.state.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(self.state / "knowledge.sqlite3"), timeout=60,
                                  check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.executescript(SCHEMA)
            self.db.commit()

    # ------------------------------------------------------------------ 基础
    def _write(self, sql, params=()):
        with self.lock:
            cur = self.db.execute(sql, params)
            self.db.commit()
            return cur.lastrowid

    def _rows(self, sql, params=()):
        with self.lock:
            rows = self.db.execute(sql, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            for k in JSON_COLUMNS & d.keys():
                if d[k] is not None:
                    d[k] = json.loads(d[k])
            out.append(d)
        return out

    @staticmethod
    def _encode(row):
        return {k: (json.dumps(v) if k in JSON_COLUMNS and v is not None else v) for k, v in row.items()}

    def _upsert(self, table, key, row):
        row = self._encode(row)
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        updates = ", ".join(f"{c}=excluded.{c}" for c in row if c != key)
        self._write(f"INSERT INTO {table}({cols}) VALUES({marks}) "
                    f"ON CONFLICT({key}) DO UPDATE SET {updates}", tuple(row.values()))

    # ------------------------------------------------------------------ CAS
    def put_blob(self, path):
        sha = sha256_file(path)
        dest = self.blob_path(sha)
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(f".{uuid.uuid4().hex}")
            shutil.copyfile(path, tmp)
            os.replace(tmp, dest)
        return sha

    def blob_path(self, sha):
        return self.state / "cas" / sha[:2] / sha

    # ------------------------------------------------------------------ 目标
    def upsert_target(self, fingerprint, **fields):
        now = time.time()
        existing = self.get_target(fingerprint)
        row = {"fingerprint": fingerprint, "last_seen": now, **fields}
        if not existing:
            row.setdefault("first_seen", now)
            row.setdefault("status", "queued")
        self._upsert("targets", "fingerprint", row)
        return existing is None

    def get_target(self, fingerprint):
        rows = self._rows("SELECT * FROM targets WHERE fingerprint=?", (fingerprint,))
        return rows[0] if rows else None

    def targets(self, kernel=None, status=None):
        sql, params = "SELECT * FROM targets WHERE 1=1", []
        if kernel:
            sql += " AND kernel=?"
            params.append(kernel)
        if status:
            sql += " AND status=?"
            params.append(status)
        return self._rows(sql + " ORDER BY last_seen DESC", params)

    def latest_target(self, kernel):
        rows = self.targets(kernel=kernel)
        return rows[0] if rows else None

    def set_target(self, fingerprint, **fields):
        sets = ", ".join(f"{k}=?" for k in fields)
        self._write(f"UPDATE targets SET {sets} WHERE fingerprint=?",
                    tuple(self._encode(fields).values()) + (fingerprint,))

    # ------------------------------------------------------------------ 测量
    def add_trial(self, row):
        row = self._encode({**row, "created": time.time()})
        cols = ", ".join(row)
        return self._write(f"INSERT INTO trials({cols}) VALUES({', '.join('?' for _ in row)})",
                           tuple(row.values()))

    def trials(self, fingerprint, profile=None):
        sql, params = "SELECT * FROM trials WHERE fingerprint=?", [fingerprint]
        if profile:
            sql += " AND profile=?"
            params.append(profile)
        return self._rows(sql + " ORDER BY id", params)

    def find_trial(self, fingerprint, config_key, profile, evaluator_fp, allow_history=True):
        """可复用的测量：相同配置 + 相同评测器；历史导入的先验也可复用（仅用于搜索）。"""
        history = "OR origin LIKE 'history:%'" if allow_history else ""
        rows = self._rows(
            "SELECT * FROM trials WHERE fingerprint=? AND config_key=? AND profile=? "
            f"AND (evaluator_fp=? {history}) "
            f"AND status IN {FEASIBLE + INFEASIBLE} ORDER BY id DESC LIMIT 1",
            (fingerprint, config_key, profile, evaluator_fp))
        return rows[0] if rows else None

    def find_cubin(self, fingerprint, cubin_sha, profile, evaluator_fp, allow_history=True):
        history = "OR origin LIKE 'history:%'" if allow_history else ""
        rows = self._rows(
            "SELECT * FROM trials WHERE fingerprint=? AND cubin_sha=? AND profile=? "
            f"AND (evaluator_fp=? {history}) "
            "AND status IN ('passed', 'infeasible') ORDER BY id LIMIT 1",
            (fingerprint, cubin_sha, profile, evaluator_fp))
        return rows[0] if rows else None

    # ------------------------------------------------------------------ 历史
    def add_history(self, row):
        row = self._encode(row)
        cols = ", ".join(row)
        self._write(f"INSERT OR REPLACE INTO history({cols}) VALUES({', '.join('?' for _ in row)})",
                    tuple(row.values()))

    def history(self, kernel=None):
        if kernel:
            return self._rows("SELECT * FROM history WHERE kernel=? ORDER BY id", (kernel,))
        return self._rows("SELECT * FROM history ORDER BY id")

    # ------------------------------------------------------------------ 推荐
    def put_recommendation(self, rec):
        now = time.time()
        old = self.get_recommendation(rec["fingerprint"])
        self._upsert("recommendations", "fingerprint",
                     {**rec, "created": old["created"] if old else now, "updated": now})

    def get_recommendation(self, fingerprint):
        rows = self._rows("SELECT * FROM recommendations WHERE fingerprint=?", (fingerprint,))
        return rows[0] if rows else None

    def recommendations(self, kernel=None):
        if kernel:
            return self._rows("SELECT * FROM recommendations WHERE kernel=? ORDER BY updated DESC", (kernel,))
        return self._rows("SELECT * FROM recommendations ORDER BY updated DESC")

    def set_recommendation_status(self, fingerprint, status, note=None):
        rec = self.get_recommendation(fingerprint)
        if not rec:
            raise KeyError(fingerprint)
        evidence = rec["evidence"] or {}
        if note:
            evidence.setdefault("status_log", []).append({"time": time.time(), "status": status, "note": note})
        self._write("UPDATE recommendations SET status=?, evidence=?, updated=? WHERE fingerprint=?",
                    (status, json.dumps(evidence), time.time(), fingerprint))

    def rules_for(self, stage, input_sha):
        """shim 查询：哪些推荐的某阶段输入恰好是这个文件（按内容哈希）。"""
        out = []
        for rec in self._rows("SELECT * FROM recommendations WHERE status IN ('validated', 'accepted') "
                              "ORDER BY updated DESC"):
            for rule in rec["stage_rules"] or []:
                if rule["stage"] == stage and rule["input_sha"] == input_sha:
                    out.append((rec, rule))
        return out

    # ------------------------------------------------------------------ 观察
    def observe(self, tool, argv, input_sha, kernel, action, detail):
        self._write("INSERT INTO observations(time, tool, argv, input_sha, kernel, action, detail) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?)",
                    (time.time(), tool, json.dumps(argv), input_sha, kernel, action, detail))

    def observations(self, limit=20):
        return self._rows("SELECT * FROM observations ORDER BY id DESC LIMIT ?", (limit,))


def register(project, kb, kernel, input_path, source):
    """把内核输入快照进 CAS 并登记为调优目标；返回 (fingerprint, 是否新目标)。"""
    input_sha = kb.put_blob(input_path)
    toolchain_fp = project.toolchain_fingerprint()
    fp = project.kernel_fingerprint(kernel, input_sha, toolchain_fp)
    new = kb.upsert_target(fp, kernel=kernel, input_sha=input_sha, toolchain_fp=toolchain_fp, source=source)
    return fp, new
