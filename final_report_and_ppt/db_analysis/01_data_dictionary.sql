-- 由 information_schema 匯出欄位資訊，供產生 data dictionary（以 | 分隔，不對齊）
\pset format unaligned
\pset fieldsep '|'
\pset footer off
SELECT c.table_name, c.ordinal_position, c.column_name,
       CASE WHEN c.data_type = 'character varying' THEN 'varchar(' || c.character_maximum_length || ')'
            WHEN c.data_type = 'character' THEN 'char(' || c.character_maximum_length || ')'
            WHEN c.data_type = 'timestamp with time zone' THEN 'timestamptz'
            ELSE c.data_type END AS data_type,
       c.is_nullable, coalesce(c.column_default, '') AS column_default, c.is_identity
FROM information_schema.columns c
WHERE c.table_schema = 'public'
ORDER BY c.table_name, c.ordinal_position;
