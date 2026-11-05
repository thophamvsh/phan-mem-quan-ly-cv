from django.db import migrations


def install(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("""
    -- Django may initialize auto_now during AddField; old modification times are unknown.
    UPDATE thongsothuyvan_thongsosanxuat SET updated_at = NULL;
    CREATE FUNCTION vsh_qve_fields(r thongsothuyvan_thongsosanxuat)
    RETURNS jsonb LANGUAGE sql AS $$
      SELECT jsonb_build_object('plant', r.nha_may, 'timestamp', r.thoi_gian,
        'qve', r.cot_i, 'row_actor_id', r.updated_by_id,
        'actor_basis', 'row_metadata_not_session_identity')
    $$;
    CREATE FUNCTION vsh_production_stamp() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN NEW.updated_at = clock_timestamp(); RETURN NEW; END $$;
    CREATE TRIGGER vsh_production_stamp BEFORE INSERT OR UPDATE
      ON thongsothuyvan_thongsosanxuat FOR EACH ROW EXECUTE FUNCTION vsh_production_stamp();
    CREATE FUNCTION vsh_production_history() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP = 'INSERT' THEN
        INSERT INTO thongsothuyvan_productionqverevision
          (record_id, recorded_at, operation, old_value, new_value)
          VALUES (NEW.id, clock_timestamp(), 'insert', NULL, vsh_qve_fields(NEW));
      ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO thongsothuyvan_productionqverevision
          (record_id, recorded_at, operation, old_value, new_value)
          VALUES (OLD.id, clock_timestamp(), 'delete', vsh_qve_fields(OLD), NULL);
      ELSIF (OLD.cot_i, OLD.thoi_gian, OLD.nha_may)
          IS DISTINCT FROM (NEW.cot_i, NEW.thoi_gian, NEW.nha_may) THEN
        INSERT INTO thongsothuyvan_productionqverevision
          (record_id, recorded_at, operation, old_value, new_value)
          VALUES (NEW.id, clock_timestamp(), 'update', vsh_qve_fields(OLD), vsh_qve_fields(NEW));
      END IF;
      RETURN NULL;
    END $$;
    CREATE TRIGGER vsh_production_history AFTER INSERT OR UPDATE OR DELETE
      ON thongsothuyvan_thongsosanxuat FOR EACH ROW EXECUTE FUNCTION vsh_production_history();
    INSERT INTO thongsothuyvan_productionqverevision
      (record_id, recorded_at, operation, old_value, new_value)
      SELECT id, clock_timestamp(), 'baseline', NULL, vsh_qve_fields(p)
      FROM thongsothuyvan_thongsosanxuat p;
    """)


def uninstall(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("""
      DROP TRIGGER IF EXISTS vsh_production_history ON thongsothuyvan_thongsosanxuat;
      DROP TRIGGER IF EXISTS vsh_production_stamp ON thongsothuyvan_thongsosanxuat;
      DROP FUNCTION IF EXISTS vsh_production_history();
      DROP FUNCTION IF EXISTS vsh_production_stamp();
      DROP FUNCTION IF EXISTS vsh_qve_fields(thongsothuyvan_thongsosanxuat);
    """)


class Migration(migrations.Migration):
    dependencies = [("thongsothuyvan", "0027_b0_readiness_and_production_history")]
    operations = [migrations.RunPython(install, uninstall)]
