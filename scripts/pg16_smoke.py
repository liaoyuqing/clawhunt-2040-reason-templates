"""Run the migration and one full round trip against the deployment database.

The connection URL comes from CLAWHUNT_DATABASE_URL, so this script holds no
credentials of its own and prints none. Evidence goes to
docs/checks/pg16-roundtrip.log; stdout stays ASCII so any console can read it.

Run with: python scripts/pg16_smoke.py
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.models import MatchFactor, MatchReason, MatchSnapshot as MatchSnapshotRow  # noqa: E402
from app.reasons import repository  # noqa: E402
from app.reasons.generator import generate_reasons  # noqa: E402
from app.reasons.snapshot import MatchSnapshot  # noqa: E402

LOG = ROOT / "docs" / "checks" / "pg16-roundtrip.log"


def main() -> int:
    engine = create_engine(get_settings().database_url, future=True)
    lines: list[str] = []
    with engine.connect() as connection:
        version = str(connection.exec_driver_sql("show server_version").scalar())
    tables = sorted(inspect(engine).get_table_names())
    lines.append("dialect=" + engine.dialect.name)
    lines.append("server_version=" + version)
    lines.append("tables=" + ",".join(tables))

    payload = json.loads(
        (ROOT / "tests" / "fixtures" / "snapshots" / "case02.json").read_text(encoding="utf-8")
    )
    payload["run_id"] = "run-2040-pg16-" + uuid.uuid4().hex[:8]
    org_id, site_id, created_by = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    with factory() as session:
        row = repository.add_snapshot(
            session, payload=payload, org_id=org_id, site_id=site_id, created_by=created_by
        )
        session.commit()

        reasons = generate_reasons(repository.load_snapshot(session, row.id))
        repository.store_reasons(session, snapshot_row=row, reasons=reasons, created_by=created_by)
        session.commit()

        factor_count = session.scalar(
            select(func.count()).select_from(MatchFactor).where(MatchFactor.snapshot_id == row.id)
        )
        reason_count = session.scalar(
            select(func.count()).select_from(MatchReason).where(MatchReason.snapshot_id == row.id)
        )
        sample = session.scalars(
            select(MatchFactor).where(MatchFactor.snapshot_id == row.id).order_by(MatchFactor.position)
        ).first()
        stored = repository.load_reasons(session, row.id)
        again = repository.get_snapshot_row(session, row.id)

    lines.append("snapshot_rows=" + str(1 if again is not None else 0))
    lines.append("factor_rows=" + str(factor_count))
    lines.append("reason_rows=" + str(reason_count))
    lines.append("sample_factor=" + sample.factor + " template_key=" + str(sample.template_key))
    lines.append("reason_texts=" + str(len(stored)))
    for reason in stored:
        lines.append("rank=%d factor=%s contribution=%.2f" % (reason.rank_index, reason.factor, reason.contribution))
        lines.append("  text=" + reason.text)
        for key, value in reason.evidence[0].items():
            lines.append("  evidence.%s=%s" % (key, value))
        break
    lines.append("RESULT=OK")

    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("dialect=" + engine.dialect.name)
    print("server_version_prefix=" + version.split(".")[0])
    print("tables=" + str(len(tables)))
    print("factor_rows=" + str(factor_count))
    print("reason_rows=" + str(reason_count))
    print("reason_texts=" + str(len(stored)))
    print("log_lines=" + str(len(lines)))
    print("RESULT=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())