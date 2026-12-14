"""Focused staging gates; tests never connect to a real database."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('staging_launch',Path(__file__).with_name('launch.py'))
launch=importlib.util.module_from_spec(spec);spec.loader.exec_module(launch)
ENV={'WORKBALANCE_CODE_REVISION':'a'*40,'WORKBALANCE_BACKEND_IMAGE':'sha256:'+'b'*64,'WORKBALANCE_FRONTEND_IMAGE':'sha256:'+'c'*64}

def release():
    return {'migration_authorized':True,'startup_authorized':True,'evidence_inventory_approved':True,
        'code_revision':ENV['WORKBALANCE_CODE_REVISION'],'backend_image':ENV['WORKBALANCE_BACKEND_IMAGE'],
        'frontend_image':ENV['WORKBALANCE_FRONTEND_IMAGE'],'database':'workbalance','username':'workbalance',
        'database_host':'workbalance-ai-db-1','database_port':5432,'postgres_system_id':'7706900682057609250',
        'alembic_revision':'e64a1b7c903d','verified_backup_sha256':'d'*64}

def protected(path,text):
    path.write_text(text);path.chmod(0o600);return path

@pytest.mark.parametrize('flag',['migration_authorized','startup_authorized','evidence_inventory_approved'])
def test_missing_approval_never_reaches_database(tmp_path,monkeypatch,capsys,flag):
    data=release();data[flag]=False
    gate=protected(tmp_path/'release.json',json.dumps(data))
    monkeypatch.setenv('WORKBALANCE_RELEASE_FILE',str(gate))
    for k,v in ENV.items():monkeypatch.setenv(k,v)
    def forbidden(*args):pytest.fail('No DB connection or application startup permitted')
    monkeypatch.setattr(launch,'database_preflight',forbidden)
    monkeypatch.setattr(launch.os,'execv',forbidden)
    assert launch.main()==78
    assert 'Başlatma engellendi' in capsys.readouterr().err


def test_absent_release_blocks_before_secret_or_database(monkeypatch,tmp_path):
    monkeypatch.setenv('WORKBALANCE_RELEASE_FILE',str(tmp_path/'does-not-exist'))
    monkeypatch.setattr(launch,'database_url',lambda *args:pytest.fail('Secret may not be read before approval'))
    assert launch.main()==78

@pytest.mark.parametrize('change',[{'code_revision':'0'*40},{'alembic_revision':'4977dcf39129'},{'database':'workbalance_test'},{'postgres_system_id':''},{'backend_image':'latest'}])
def test_release_binds_verified_artifacts_and_target(tmp_path,change):
    path=protected(tmp_path/'release.json',json.dumps({**release(),**change}))
    with pytest.raises(ValueError):launch.release_record(path,ENV)


def test_protected_gate_and_secret_must_not_be_world_readable(tmp_path):
    path=protected(tmp_path/'release.json',json.dumps(release()));path.chmod(0o644)
    with pytest.raises(ValueError):launch.release_record(path,ENV)


def test_connection_secret_is_bound_to_approved_target_and_cannot_redirect(tmp_path):
    path=protected(tmp_path/'dsn','postgresql+psycopg://workbalance:not-real@workbalance-ai-db-1:5432/workbalance')
    assert launch.database_url(path,release()).startswith('postgresql+psycopg:')
    for value in ['postgresql+psycopg://workbalance:not-real@another:5432/workbalance','postgresql+psycopg://workbalance:not-real@workbalance-ai-db-1:5432/workbalance?host=another']:
        path.write_text(value)
        with pytest.raises(ValueError):launch.database_url(path,release())


def test_private_storage_requires_exact_metadata_and_preserves_orphans(tmp_path):
    root=tmp_path/'objects';root.mkdir(mode=0o700)
    key='a'*32+'.png';content=b'private-test-object';p=protected(root/key,content.decode())
    items=[(key,len(content),hashlib.sha256(content).hexdigest())]
    launch.private_objects(root,items)
    p.write_bytes(b'x'*len(content))
    with pytest.raises(ValueError,match='checksum'):launch.private_objects(root,items)
    p.write_bytes(content);orphan=protected(root/('b'*32+'.png'),'unreconciled')
    with pytest.raises(ValueError,match='inventory'):launch.private_objects(root,items)
    assert orphan.exists()


def test_symlinked_or_permissive_private_storage_rejected(tmp_path):
    root=tmp_path/'objects';root.mkdir(mode=0o755)
    with pytest.raises(ValueError):launch.private_objects(root,[])
    link=tmp_path/'link';link.symlink_to(root)
    with pytest.raises(ValueError):launch.private_objects(link,[])

@pytest.mark.parametrize('mismatch',['identity','revision'])
def test_database_guard_is_read_only_and_blocks_mismatched_identity_or_unmigrated_schema(monkeypatch,tmp_path,mismatch):
    import sqlalchemy
    observed={}
    class Result:
        def one(self):return ('other' if mismatch=='identity' else 'workbalance','workbalance','7706900682057609250')
    class Connection:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def execute(self,statement):
            observed.setdefault('statements',[]).append(str(statement));return Result()
        def scalar(self,statement):return '4977dcf39129'
    class Engine:
        def connect(self):return Connection()
        def dispose(self):observed['disposed']=True
    def engine(raw,**kwargs):observed['connect_args']=kwargs['connect_args'];return Engine()
    monkeypatch.setattr(sqlalchemy,'create_engine',engine)
    with pytest.raises(ValueError):launch.database_preflight('not-a-real-connection',release(),tmp_path)
    assert 'default_transaction_read_only=on' in observed['connect_args']['options']
    assert observed['statements'][0]=='SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'
    assert observed['disposed']


def test_approved_start_executes_only_uvicorn(monkeypatch,tmp_path):
    gate=protected(tmp_path/'release.json',json.dumps(release()))
    dsn=protected(tmp_path/'database_url','postgresql+psycopg://workbalance:not-real@workbalance-ai-db-1:5432/workbalance')
    for k,v in {**ENV,'WORKBALANCE_RELEASE_FILE':str(gate),'WORKBALANCE_DATABASE_SECRET':str(dsn),'EVIDENCE_STORAGE_DIR':str(tmp_path/'objects')}.items():monkeypatch.setenv(k,v)
    monkeypatch.setenv('DATABASE_URL','')
    calls=[]
    monkeypatch.setattr(launch,'database_preflight',lambda *args:calls.append('preflight'))
    monkeypatch.setattr(launch.os,'execv',lambda executable,argv:calls.append(argv))
    assert launch.main()==0
    assert calls[0]=='preflight' and calls[1][1:4]==['-m','uvicorn','app.main:app']
    assert 'alembic' not in ' '.join(calls[1])
