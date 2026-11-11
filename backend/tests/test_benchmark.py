import os
from pathlib import Path
import pytest
from sqlalchemy import create_engine,text
from app.benchmark import run_benchmark

URL=os.getenv('BENCHMARK_DATABASE_URL','postgresql+psycopg://workbalance:benchmark-only@localhost:5435/workbalance_benchmark')

def test_benchmark_isolated_repeatable_and_validated(tmp_path):
    result=run_benchmark(URL,tmp_path,repeats=2,budget_seconds=2)
    assert len(result['rows'])==24
    assert all(result['repeatability'].values())
    assert all(row['hard_constraint_violations']==0 and row['window_feasible_count']==row['window_feasibility_denominator'] for row in result['rows'])
    scarce={row['method']:row for row in result['rows'] if row['scenario']=='scarce_specialist' and row['repeat']==1}
    assert scarce['B1_FIRST_FEASIBLE']['priority_weighted_coverage']==7
    assert scarce['B4_CP_SAT']['priority_weighted_coverage']==10
    assert all(row['compute_seconds']>=0 and row['nominal_runtime_budget_seconds']==2 for row in result['rows'])
    assert (tmp_path/'benchmark-results.csv').is_file() and (tmp_path/'benchmark-results.json').is_file()
    engine=create_engine(URL)
    try:
        with engine.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM information_schema.schemata WHERE schema_name LIKE 'benchmark_%'"))==0
    finally:engine.dispose()

def test_benchmark_refuses_application_and_test_database(tmp_path):
    for database in ['workbalance','workbalance_test']:
        with pytest.raises(RuntimeError):run_benchmark(f'postgresql+psycopg://user:password@localhost/{database}',tmp_path)
