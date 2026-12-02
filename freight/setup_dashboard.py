"""Create the dashboard login and verify its analytics-only access."""

import os

import psycopg
from psycopg import sql


def main():
    password = os.environ.get("DASHBOARD_PASSWORD")
    if not password:
        raise ValueError("Set DASHBOARD_PASSWORD before running setup.")

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s",
                ("freight_dashboard",),
            )
            if cur.fetchone() is None:
                cur.execute("CREATE ROLE freight_dashboard LOGIN")

            cur.execute(
                sql.SQL("ALTER ROLE freight_dashboard PASSWORD {}").format(
                    sql.Literal(password)
                )
            )
            cur.execute("GRANT CONNECT ON DATABASE freight TO freight_dashboard")
            cur.execute("GRANT USAGE ON SCHEMA analytics TO freight_dashboard")
            cur.execute("""
                GRANT SELECT ON analytics.faf_mode_flows,
                                analytics.cfs_state_mode
                TO freight_dashboard
            """)

            cur.execute("""
                SELECT
                    has_table_privilege(
                        'freight_dashboard',
                        'analytics.faf_mode_flows', 'SELECT'
                    ),
                    has_table_privilege(
                        'freight_dashboard',
                        'analytics.cfs_state_mode', 'SELECT'
                    ),
                    has_table_privilege(
                        'freight_dashboard',
                        'warehouse.fact_faf_flow', 'INSERT'
                    ),
                    has_table_privilege(
                        'freight_dashboard',
                        'warehouse.fact_cfs_state_mode', 'INSERT'
                    )
            """)
            permissions = cur.fetchone()
            if permissions != (True, True, False, False):
                raise RuntimeError(
                    f"Unexpected dashboard permissions: {permissions}"
                )

    print("Dashboard account ready: both views readable; fact-table INSERT denied.")


if __name__ == "__main__":
    main()
