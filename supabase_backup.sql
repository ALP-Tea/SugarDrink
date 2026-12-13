--
-- PostgreSQL database dump
--

\restrict BQb1eaFsm0rClV6SToJbaIdx4AscjVSpuRjB1v3vCWNmQWzG34guGU6GkGRj0cQ

-- Dumped from database version 17.12
-- Dumped by pg_dump version 19.0

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

ALTER TABLE IF EXISTS ONLY public.user_favorites DROP CONSTRAINT IF EXISTS user_favorites_user_id_fkey;
ALTER TABLE IF EXISTS ONLY public.user_favorites DROP CONSTRAINT IF EXISTS user_favorites_store_id_product_id_fkey;
ALTER TABLE IF EXISTS ONLY public.stores DROP CONSTRAINT IF EXISTS stores_owner_id_fkey;
ALTER TABLE IF EXISTS ONLY public.stores DROP CONSTRAINT IF EXISTS stores_city_name_district_name_fkey;
ALTER TABLE IF EXISTS ONLY public.stores DROP CONSTRAINT IF EXISTS stores_brand_name_fkey;
ALTER TABLE IF EXISTS ONLY public.store_products DROP CONSTRAINT IF EXISTS store_products_store_id_fkey;
ALTER TABLE IF EXISTS ONLY public.store_products DROP CONSTRAINT IF EXISTS store_products_product_id_fkey;
ALTER TABLE IF EXISTS ONLY public.store_monthly_views DROP CONSTRAINT IF EXISTS store_monthly_views_store_id_fkey;
ALTER TABLE IF EXISTS ONLY public.products DROP CONSTRAINT IF EXISTS products_brand_name_fkey;
ALTER TABLE IF EXISTS ONLY public.product_ratings DROP CONSTRAINT IF EXISTS product_ratings_user_id_fkey;
ALTER TABLE IF EXISTS ONLY public.product_ratings DROP CONSTRAINT IF EXISTS product_ratings_store_id_product_id_fkey;
ALTER TABLE IF EXISTS ONLY public.product_categories DROP CONSTRAINT IF EXISTS product_categories_product_id_fkey;
ALTER TABLE IF EXISTS ONLY public.product_categories DROP CONSTRAINT IF EXISTS product_categories_category_name_fkey;
ALTER TABLE IF EXISTS ONLY public.districts DROP CONSTRAINT IF EXISTS districts_city_name_fkey;
DROP INDEX IF EXISTS public.idx_stores_owner;
DROP INDEX IF EXISTS public.idx_stores_loc_cover;
DROP INDEX IF EXISTS public.idx_store_products_store_cover;
DROP INDEX IF EXISTS public.idx_store_products_prod_store;
DROP INDEX IF EXISTS public.idx_ratings_updated_prod_score;
DROP INDEX IF EXISTS public.idx_ratings_store_prod_score;
DROP INDEX IF EXISTS public.idx_products_name_trgm;
DROP INDEX IF EXISTS public.idx_products_brand;
DROP INDEX IF EXISTS public.idx_product_categories_cat_prod;
DROP INDEX IF EXISTS public.idx_monthly_views_rank;
ALTER TABLE IF EXISTS ONLY public.users DROP CONSTRAINT IF EXISTS users_pkey;
ALTER TABLE IF EXISTS ONLY public.users DROP CONSTRAINT IF EXISTS users_bind_email_key;
ALTER TABLE IF EXISTS ONLY public.user_favorites DROP CONSTRAINT IF EXISTS user_favorites_pkey;
ALTER TABLE IF EXISTS ONLY public.stores DROP CONSTRAINT IF EXISTS stores_pkey;
ALTER TABLE IF EXISTS ONLY public.stores DROP CONSTRAINT IF EXISTS stores_brand_name_city_name_district_name_store_name_key;
ALTER TABLE IF EXISTS ONLY public.store_products DROP CONSTRAINT IF EXISTS store_products_pkey;
ALTER TABLE IF EXISTS ONLY public.store_monthly_views DROP CONSTRAINT IF EXISTS store_monthly_views_pkey;
ALTER TABLE IF EXISTS ONLY public.products DROP CONSTRAINT IF EXISTS products_pkey;
ALTER TABLE IF EXISTS ONLY public.products DROP CONSTRAINT IF EXISTS products_brand_name_product_name_key;
ALTER TABLE IF EXISTS ONLY public.product_ratings DROP CONSTRAINT IF EXISTS product_ratings_pkey;
ALTER TABLE IF EXISTS ONLY public.product_categories DROP CONSTRAINT IF EXISTS product_categories_pkey;
ALTER TABLE IF EXISTS ONLY public.ip_rate_limits DROP CONSTRAINT IF EXISTS ip_rate_limits_pkey;
ALTER TABLE IF EXISTS ONLY public.districts DROP CONSTRAINT IF EXISTS districts_pkey;
ALTER TABLE IF EXISTS ONLY public.cities DROP CONSTRAINT IF EXISTS cities_pkey;
ALTER TABLE IF EXISTS ONLY public.categories DROP CONSTRAINT IF EXISTS categories_pkey;
ALTER TABLE IF EXISTS ONLY public.brands DROP CONSTRAINT IF EXISTS brands_pkey;
DROP TABLE IF EXISTS public.users;
DROP TABLE IF EXISTS public.user_favorites;
DROP TABLE IF EXISTS public.stores;
DROP TABLE IF EXISTS public.store_products;
DROP TABLE IF EXISTS public.store_monthly_views;
DROP TABLE IF EXISTS public.products;
DROP TABLE IF EXISTS public.product_ratings;
DROP TABLE IF EXISTS public.product_categories;
DROP TABLE IF EXISTS public.ip_rate_limits;
DROP TABLE IF EXISTS public.districts;
DROP TABLE IF EXISTS public.cities;
DROP TABLE IF EXISTS public.categories;
DROP TABLE IF EXISTS public.brands;
DROP FUNCTION IF EXISTS public.rls_auto_enable();
DROP FUNCTION IF EXISTS public.increment_store_view(p_store_id integer);
DROP SCHEMA IF EXISTS public;
--
-- Name: public; Type: SCHEMA; Schema: -; Owner: pg_database_owner
--

CREATE SCHEMA public;


ALTER SCHEMA public OWNER TO pg_database_owner;

--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: pg_database_owner
--

COMMENT ON SCHEMA public IS 'standard public schema';


--
-- Name: increment_store_view(integer); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.increment_store_view(p_store_id integer) RETURNS void
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_ym CHAR(7) := to_char(NOW() AT TIME ZONE 'Asia/Taipei', 'YYYY-MM');
BEGIN
    INSERT INTO store_monthly_views (store_id, year_month, view_count)
    VALUES (p_store_id, v_ym, 1)
    ON CONFLICT (store_id, year_month)
    DO UPDATE SET view_count = store_monthly_views.view_count + 1;
END;
$$;


ALTER FUNCTION public.increment_store_view(p_store_id integer) OWNER TO postgres;

--
-- Name: rls_auto_enable(); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.rls_auto_enable() RETURNS event_trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'pg_catalog'
    AS $$
DECLARE
  cmd record;
  tbl name;
BEGIN
  FOR cmd IN
    SELECT *
    FROM pg_event_trigger_ddl_commands()
    WHERE command_tag IN ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO')
      AND object_type IN ('table','partitioned table')
  LOOP
     IF cmd.schema_name IS NOT NULL AND cmd.schema_name IN ('public') AND cmd.schema_name NOT IN ('pg_catalog','information_schema') AND cmd.schema_name NOT LIKE 'pg_toast%' AND cmd.schema_name NOT LIKE 'pg_temp%' THEN
      BEGIN
        SELECT c.relname INTO tbl FROM pg_catalog.pg_class c WHERE c.oid = cmd.objid;
        EXECUTE format('alter table if exists %I.%I enable row level security', cmd.schema_name, tbl);
        RAISE LOG 'rls_auto_enable: enabled RLS on %', cmd.object_identity;
      EXCEPTION
        WHEN OTHERS THEN
          RAISE LOG 'rls_auto_enable: failed to enable RLS on %', cmd.object_identity;
      END;
     ELSE
        RAISE LOG 'rls_auto_enable: skip % (either system schema or not in enforced list: %.)', cmd.object_identity, cmd.schema_name;
     END IF;
  END LOOP;
END;
$$;


ALTER FUNCTION public.rls_auto_enable() OWNER TO postgres;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: brands; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.brands (
    brand_name character varying(100) NOT NULL
);


ALTER TABLE public.brands OWNER TO postgres;

--
-- Name: categories; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.categories (
    category_name character varying(50) NOT NULL,
    CONSTRAINT chk_fixed_categories CHECK (((category_name)::text = ANY ((ARRAY['純茶'::character varying, '奶類'::character varying, '調飲'::character varying, '果茶'::character varying, '其他'::character varying])::text[])))
);


ALTER TABLE public.categories OWNER TO postgres;

--
-- Name: cities; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.cities (
    city_name character varying(50) NOT NULL
);


ALTER TABLE public.cities OWNER TO postgres;

--
-- Name: districts; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.districts (
    city_name character varying(50) NOT NULL,
    district_name character varying(50) NOT NULL
);


ALTER TABLE public.districts OWNER TO postgres;

--
-- Name: ip_rate_limits; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.ip_rate_limits (
    ip_address character varying(45) NOT NULL,
    failed_attempts integer DEFAULT 0 NOT NULL,
    banned_until timestamp with time zone,
    last_attempt_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.ip_rate_limits OWNER TO postgres;

--
-- Name: product_categories; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.product_categories (
    product_id bigint NOT NULL,
    category_name character varying(50) NOT NULL,
    CONSTRAINT chk_product_fixed_categories CHECK (((category_name)::text = ANY ((ARRAY['純茶'::character varying, '奶類'::character varying, '調飲'::character varying, '果茶'::character varying, '其他'::character varying])::text[])))
);


ALTER TABLE public.product_categories OWNER TO postgres;

--
-- Name: product_ratings; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.product_ratings (
    user_id character varying(50) NOT NULL,
    store_id integer NOT NULL,
    product_id bigint NOT NULL,
    score smallint NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    comment character varying(500),
    is_edited boolean DEFAULT false NOT NULL,
    is_deleted boolean DEFAULT false NOT NULL,
    CONSTRAINT product_ratings_score_check CHECK (((score >= 1) AND (score <= 10)))
);


ALTER TABLE public.product_ratings OWNER TO postgres;

--
-- Name: products; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.products (
    product_id bigint NOT NULL,
    brand_name character varying(100) NOT NULL,
    product_name character varying(100) NOT NULL,
    default_price integer NOT NULL,
    CONSTRAINT products_default_price_check CHECK ((default_price >= 0))
);


ALTER TABLE public.products OWNER TO postgres;

--
-- Name: products_product_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.products ALTER COLUMN product_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.products_product_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: store_monthly_views; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.store_monthly_views (
    store_id integer NOT NULL,
    year_month character(7) NOT NULL,
    view_count integer DEFAULT 0 NOT NULL,
    CONSTRAINT store_monthly_views_view_count_check CHECK ((view_count >= 0))
);


ALTER TABLE public.store_monthly_views OWNER TO postgres;

--
-- Name: store_products; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.store_products (
    store_id integer NOT NULL,
    product_id bigint NOT NULL,
    sell_price integer NOT NULL,
    is_available boolean DEFAULT true NOT NULL,
    CONSTRAINT store_products_sell_price_check CHECK ((sell_price >= 0))
);


ALTER TABLE public.store_products OWNER TO postgres;

--
-- Name: stores; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.stores (
    store_id integer NOT NULL,
    owner_id character varying(50) NOT NULL,
    brand_name character varying(100) NOT NULL,
    city_name character varying(50) NOT NULL,
    district_name character varying(50) NOT NULL,
    store_name character varying(100) NOT NULL,
    operating_status character varying(20) DEFAULT 'CLOSED'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT stores_operating_status_check CHECK (((operating_status)::text = ANY ((ARRAY['OPEN'::character varying, 'CLOSED'::character varying, 'BREAK'::character varying])::text[])))
);


ALTER TABLE public.stores OWNER TO postgres;

--
-- Name: stores_store_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.stores ALTER COLUMN store_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.stores_store_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: user_favorites; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.user_favorites (
    user_id character varying(50) NOT NULL,
    store_id integer NOT NULL,
    product_id bigint NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.user_favorites OWNER TO postgres;

--
-- Name: users; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.users (
    user_id character varying(50) NOT NULL,
    password_hashed text NOT NULL,
    bind_email character varying(255),
    role character varying(20) DEFAULT 'normal_user'::character varying NOT NULL,
    failed_login_attempts integer DEFAULT 0 NOT NULL,
    locked_until timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT users_role_check CHECK (((role)::text = ANY ((ARRAY['normal_user'::character varying, 'store_owner'::character varying])::text[]))),
    CONSTRAINT users_user_id_check CHECK ((length(TRIM(BOTH FROM user_id)) >= 2))
);


ALTER TABLE public.users OWNER TO postgres;

--
-- Data for Name: brands; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.brands (brand_name) FROM stdin;
鶴茶樓
一沐日
50嵐
\.


--
-- Data for Name: categories; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.categories (category_name) FROM stdin;
純茶
奶類
調飲
果茶
其他
\.


--
-- Data for Name: cities; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.cities (city_name) FROM stdin;
新北市
台北市
\.


--
-- Data for Name: districts; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.districts (city_name, district_name) FROM stdin;
新北市	新店區
台北市	中正區
\.


--
-- Data for Name: ip_rate_limits; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.ip_rate_limits (ip_address, failed_attempts, banned_until, last_attempt_at) FROM stdin;
\.


--
-- Data for Name: product_categories; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.product_categories (product_id, category_name) FROM stdin;
6	純茶
10	調飲
24	奶類
3	純茶
32	純茶
31	純茶
26	果茶
39	純茶
15	奶類
4	純茶
8	純茶
2	純茶
7	純茶
29	果茶
33	純茶
19	奶類
17	奶類
37	純茶
18	奶類
13	調飲
20	奶類
9	調飲
35	純茶
22	奶類
11	調飲
14	調飲
36	純茶
21	奶類
34	純茶
28	果茶
12	調飲
25	果茶
30	純茶
38	純茶
23	奶類
27	果茶
16	奶類
5	純茶
1	純茶
40	純茶
41	純茶
42	純茶
43	純茶
44	純茶
45	純茶
46	果茶
47	果茶
48	純茶
49	純茶
50	果茶
51	調飲
52	果茶
53	果茶
54	果茶
55	果茶
56	果茶
57	果茶
58	果茶
59	果茶
60	純茶
61	果茶
62	果茶
63	奶類
64	奶類
65	奶類
66	奶類
67	奶類
68	奶類
69	奶類
70	奶類
71	奶類
72	奶類
73	奶類
74	奶類
75	奶類
76	奶類
77	奶類
78	奶類
79	奶類
80	奶類
81	奶類
82	奶類
83	奶類
84	奶類
85	奶類
86	奶類
87	調飲
88	調飲
89	果茶
90	調飲
91	調飲
92	調飲
93	純茶
94	純茶
95	純茶
96	純茶
97	果茶
98	果茶
99	果茶
100	調飲
101	調飲
102	果茶
103	果茶
104	果茶
105	果茶
106	果茶
107	果茶
108	果茶
109	調飲
110	調飲
111	調飲
112	調飲
113	調飲
114	調飲
115	調飲
116	調飲
117	調飲
118	奶類
119	奶類
120	奶類
121	調飲
122	調飲
123	調飲
124	調飲
125	奶類
126	奶類
127	奶類
128	奶類
129	奶類
130	調飲
131	調飲
132	調飲
133	調飲
134	奶類
135	奶類
136	奶類
137	奶類
138	奶類
139	奶類
140	奶類
141	奶類
142	奶類
143	奶類
144	奶類
145	奶類
146	奶類
147	奶類
148	奶類
149	果茶
150	果茶
151	果茶
152	果茶
153	調飲
154	果茶
155	果茶
156	果茶
157	調飲
158	調飲
159	果茶
\.


--
-- Data for Name: product_ratings; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.product_ratings (user_id, store_id, product_id, score, updated_at, comment, is_edited, is_deleted) FROM stdin;
tofu	4	37	8	2026-12-02 17:50:22.789217+00		f	f
tofu	4	1	8	2026-12-09 16:41:56.016793+00		t	f
tofu	4	32	8	2026-12-09 16:42:05.372205+00		t	f
11	4	1	9	2026-12-09 16:46:06.95265+00		f	f
123	4	1	5	2026-12-09 16:46:24.992303+00		f	f
13	4	1	8	2026-12-09 16:46:45.339662+00		f	f
14	4	37	7	2026-12-09 16:49:36.018741+00		f	f
14	4	1	7	2026-12-09 16:49:40.089589+00		t	f
13	4	32	10	2026-12-09 16:49:56.339274+00		f	f
13	4	37	10	2026-12-09 16:49:59.522863+00		f	f
11	4	32	5	2026-12-09 16:50:34.267429+00		t	f
11	4	37	4	2026-12-09 16:50:38.138267+00		t	f
10	4	1	8	2026-12-09 16:50:52.149255+00		t	f
10	4	32	8	2026-12-09 16:50:56.146493+00		t	f
10	4	37	8	2026-12-09 16:50:59.535263+00		f	f
123	4	37	8	2026-12-09 16:51:14.422115+00		f	f
123	4	32	8	2026-12-09 16:51:17.133836+00		f	f
15	4	32	8	2026-12-09 16:51:43.346172+00		f	f
gay1	4	2	7	2026-12-09 16:56:27.940043+00	gay	f	f
\.


--
-- Data for Name: products; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.products (product_id, brand_name, product_name, default_price) FROM stdin;
1	鶴茶樓	白鶴烏龍	35
2	鶴茶樓	黑鶴烏龍	35
3	鶴茶樓	紅鶴烏龍	40
4	鶴茶樓	蘭香綠茶	30
5	鶴茶樓	金萱青茶	35
6	鶴茶樓	鶴頂紅茶	35
7	鶴茶樓	藝伎紅茶	40
8	鶴茶樓	883蕎麥茶王	40
9	鶴茶樓	多多蘭香綠茶	55
10	鶴茶樓	多多白鶴烏龍	60
11	鶴茶樓	多多藝伎紅茶	65
12	鶴茶樓	貴妃烏龍奶蓋 綠茶	55
13	鶴茶樓	貴妃烏龍奶蓋 白鶴烏龍	60
14	鶴茶樓	貴妃烏龍奶蓋 金萱青茶	60
15	鶴茶樓	復古奶茶	55
16	鶴茶樓	黑鶴烏龍奶茶	55
17	鶴茶樓	白鶴那堤	65
18	鶴茶樓	黑鶴那堤	65
19	鶴茶樓	紅鶴那堤	70
20	鶴茶樓	鶴頂那堤	65
21	鶴茶樓	綺夢那堤	70
22	鶴茶樓	藝伎那堤	70
23	鶴茶樓	蕎麥那堤	70
24	鶴茶樓	黑鶴燕麥奶	80
25	鶴茶樓	蘋果鶴頂紅茶	65
26	鶴茶樓	柳丁蘭香綠茶	75
27	鶴茶樓	蜜桃白鶴烏龍	75
28	鶴茶樓	荔枝白鶴烏龍	75
29	鶴茶樓	葡萄鶴頂紅茶	80
30	鶴茶樓	珍珠 奶茶	65
31	鶴茶樓	珍珠 綺夢那堤	80
32	鶴茶樓	功夫烏龍茶丸 烏龍奶茶	70
33	鶴茶樓	功夫烏龍茶丸 黑鶴那堤	80
34	鶴茶樓	貴妃烏龍粉粿 奶茶	70
35	鶴茶樓	貴妃烏龍凍 紅鶴烏龍	50
36	鶴茶樓	杏仁凍 白鶴烏龍	50
37	鶴茶樓	蕎麥粉粿 蕎麥茶	55
38	鶴茶樓	鶴記鴛鴦凍 奶茶	75
39	鶴茶樓	鶴記芝麻糊凍 鶴頂那堤	85
40	一沐日	輕香烏龍綠	45
41	一沐日	糯米香茶	45
42	一沐日	島韻紅茶	40
43	一沐日	炭培烏龍	40
45	一沐日	手採高山青	40
52	一沐日	輕檸烏龍綠	65
53	一沐日	糯香檸檬茶	65
56	一沐日	荔枝烏龍	60
58	一沐日	檸檬紅茶	60
59	一沐日	檸檬高山青	60
61	一沐日	虎米Q桃	90
62	一沐日	虎蜜荔枝	90
63	一沐日	烏龍綠奶茶	60
64	一沐日	糯香奶茶	60
67	一沐日	逮丸奶茶	75
68	一沐日	極黑芝麻奶茶	70
69	一沐日	島韻紅奶茶	55
70	一沐日	烏龍奶茶	55
71	一沐日	高山青奶茶	55
72	一沐日	嫩仙草奶茶	65
73	一沐日	奶蓋烏龍綠	75
74	一沐日	奶蓋糯香茶	75
75	一沐日	奶蓋島韻紅	70
76	一沐日	奶蓋烏龍茶	70
78	一沐日	奶蓋高山青	70
79	一沐日	烏龍綠鮮奶茶	80
80	一沐日	糯香鮮奶茶	80
82	一沐日	烏龍鮮奶茶	75
83	一沐日	島韻紅鮮奶茶	75
84	一沐日	極黑芝麻鮮奶茶	85
86	一沐日	高山青鮮奶茶	75
87	一沐日	冬瓜紅茶	50
88	一沐日	冬瓜青茶	50
92	一沐日	冬瓜烏龍茶	50
44	一沐日	油切蕎麥茶	40
46	一沐日	牡丹紅柚	70
47	一沐日	粉粿牡丹紅柚	85
48	一沐日	牡丹高山青	60
49	一沐日	牡丹蕎麥茶	60
50	一沐日	粉粿牡丹檸檬	70
51	一沐日	酸梅湯烏龍綠	65
54	一沐日	粉粿桂花檸檬	70
55	一沐日	粉粿黑糖檸檬	70
57	一沐日	荔枝蘆薈	65
60	一沐日	桂花蕎麥茶	60
65	一沐日	粉粿黑糖奶茶	70
66	一沐日	黃金蕎麥奶茶	55
77	一沐日	奶蓋蕎麥茶	70
81	一沐日	蕎麥鮮奶茶	75
85	一沐日	粉粿黑糖鮮奶茶	85
89	一沐日	冬瓜檸檬	55
90	一沐日	冬瓜仙草蜜	55
91	一沐日	冬瓜蕎麥茶	50
93	50嵐	茉莉綠茶	40
94	50嵐	阿薩姆紅茶	40
95	50嵐	四季春青茶	40
96	50嵐	黃金烏龍	40
97	50嵐	檸檬綠	60
98	50嵐	梅の綠	60
99	50嵐	桔子綠	60
100	50嵐	8冰綠	60
101	50嵐	養樂多綠	60
102	50嵐	旺來紅	60
103	50嵐	旺來綠	60
104	50嵐	柚子紅	60
105	50嵐	柚子綠	60
106	50嵐	柚子青	60
107	50嵐	柚子烏	60
108	50嵐	鮮柚綠	75
109	50嵐	麵茶紅	60
110	50嵐	麵茶綠	60
111	50嵐	麵茶青	60
112	50嵐	麵茶烏	60
113	50嵐	四季春+珍波椰	50
114	50嵐	波霸紅	50
115	50嵐	波霸綠	50
116	50嵐	波霸青	50
117	50嵐	波霸烏	50
118	50嵐	波霸奶茶	60
119	50嵐	波霸奶綠	60
120	50嵐	波霸烏龍奶茶	60
121	50嵐	珍珠紅	50
122	50嵐	珍珠綠	50
123	50嵐	珍珠青	50
124	50嵐	珍珠烏	50
125	50嵐	珍珠奶茶	60
126	50嵐	珍珠奶綠	60
127	50嵐	椰果奶茶	60
128	50嵐	布丁奶茶	75
129	50嵐	布丁奶綠	75
130	50嵐	布丁紅	60
131	50嵐	布丁綠	60
132	50嵐	布丁青	60
133	50嵐	布丁烏	60
134	50嵐	奶茶	60
135	50嵐	奶綠	60
136	50嵐	紅茶瑪奇朵	60
137	50嵐	烏龍瑪奇朵	60
138	50嵐	四季奶青	60
139	50嵐	黃金烏龍奶茶	60
140	50嵐	阿華田	60
141	50嵐	麵茶奶茶	75
142	50嵐	麵茶奶綠	75
143	50嵐	紅茶拿鐵	75
144	50嵐	綠茶拿鐵	75
145	50嵐	黃金烏龍拿鐵	75
146	50嵐	阿華田拿鐵	75
147	50嵐	重焙烏龍拿鐵	75
148	50嵐	麵茶紅茶拿鐵	80
149	50嵐	檸檬汁	65
150	50嵐	金桔檸檬	65
151	50嵐	檸檬梅汁	75
152	50嵐	檸檬養樂多	80
153	50嵐	8冰茶	60
154	50嵐	柚子茶	60
155	50嵐	鮮柚汁	75
156	50嵐	葡萄柚多多	80
157	50嵐	冰淇淋紅茶	60
158	50嵐	冰淇淋綠茶	60
159	50嵐	芒果青	60
\.


--
-- Data for Name: store_monthly_views; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.store_monthly_views (store_id, year_month, view_count) FROM stdin;
8	2026-12	6
4	2026-12	137
9	2026-12	6
\.


--
-- Data for Name: store_products; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.store_products (store_id, product_id, sell_price, is_available) FROM stdin;
4	2	35	t
4	3	40	t
4	4	30	t
4	5	35	t
4	6	35	t
4	7	40	t
4	8	40	t
4	9	55	t
4	10	60	t
4	11	65	t
4	12	55	t
4	13	60	t
4	14	60	t
4	15	55	t
4	16	55	t
4	17	65	t
4	18	65	t
4	19	70	t
4	20	65	t
4	21	70	t
4	22	70	t
4	23	70	t
4	24	80	t
4	25	65	t
4	26	75	t
4	27	75	t
4	28	75	t
4	29	80	t
4	30	65	t
4	31	80	t
4	32	70	t
4	33	80	t
4	34	70	t
4	35	50	t
4	36	50	t
4	37	55	t
4	38	75	t
4	39	85	t
4	1	35	t
8	40	45	t
8	41	45	t
8	42	40	t
8	43	40	t
8	44	40	t
8	45	40	t
8	46	70	t
8	47	85	t
8	48	60	t
8	49	60	t
8	50	70	t
8	51	65	t
8	52	65	t
8	53	65	t
8	54	70	t
8	55	70	t
8	56	60	t
8	57	65	t
8	58	60	t
8	59	60	t
8	60	60	t
8	61	90	t
8	62	90	t
8	63	60	t
8	64	60	t
8	65	70	t
8	66	55	t
8	67	75	t
8	68	70	t
8	69	55	t
8	70	55	t
8	71	55	t
8	72	65	t
8	73	75	t
8	74	75	t
8	75	70	t
8	76	70	t
8	77	70	t
8	78	70	t
8	79	80	t
8	80	80	t
8	81	75	t
8	82	75	t
8	83	75	t
8	84	85	t
8	85	85	t
8	86	75	t
8	87	50	t
8	88	50	t
8	89	55	t
8	90	55	t
8	91	50	t
8	92	50	t
9	94	40	t
9	95	40	t
9	96	40	t
9	97	60	t
9	98	60	t
9	99	60	t
9	100	60	t
9	101	60	t
9	102	60	t
9	103	60	t
9	104	60	t
9	105	60	t
9	106	60	t
9	107	60	t
9	108	75	t
9	109	60	t
9	110	60	t
9	111	60	t
9	112	60	t
9	113	50	t
9	114	50	t
9	115	50	t
9	116	50	t
9	117	50	t
9	118	60	t
9	119	60	t
9	120	60	t
9	121	50	t
9	122	50	t
9	123	50	t
9	124	50	t
9	125	60	t
9	126	60	t
9	127	60	t
9	128	75	t
9	129	75	t
9	130	60	t
9	131	60	t
9	132	60	t
9	133	60	t
9	134	60	t
9	135	60	t
9	136	60	t
9	137	60	t
9	138	60	t
9	139	60	t
9	140	60	t
9	141	75	t
9	142	75	t
9	143	75	t
9	144	75	t
9	145	75	t
9	146	75	t
9	147	75	t
9	148	80	t
9	149	65	t
9	150	65	t
9	151	75	t
9	152	80	t
9	153	60	t
9	154	60	t
9	155	75	t
9	93	40	t
9	156	80	t
9	157	60	t
9	158	60	t
9	159	60	t
\.


--
-- Data for Name: stores; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.stores (store_id, owner_id, brand_name, city_name, district_name, store_name, operating_status, created_at, updated_at) FROM stdin;
4	tofu	鶴茶樓	新北市	新店區	鶴頂紅茶商店（新店七張店）	OPEN	2026-12-02 16:20:42.323638+00	2026-12-02 16:20:42.323638+00
8	onemuday	一沐日	台北市	中正區	公館羅斯福店	OPEN	2026-12-12 17:42:41.07816+00	2026-12-12 17:42:41.07816+00
9	fiftylan	50嵐	台北市	中正區	公館店	OPEN	2026-12-12 17:51:57.121622+00	2026-12-12 17:51:57.121622+00
\.


--
-- Data for Name: user_favorites; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.user_favorites (user_id, store_id, product_id, created_at) FROM stdin;
gay	4	2	2026-12-02 17:27:45.616719+00
15	4	1	2026-12-09 16:53:11.244137+00
15	4	2	2026-12-09 16:53:12.154067+00
15	4	3	2026-12-09 16:53:12.648875+00
gay1	4	1	2026-12-09 16:56:37.886765+00
\.


--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.users (user_id, password_hashed, bind_email, role, failed_login_attempts, locked_until, created_at) FROM stdin;
gay	$2b$12$Lrtmf4bnzybdhQEzZM/E7.K/40Osn0jixdIJD3FGSy52P8tUIrgrK	\N	normal_user	0	\N	2026-12-02 17:27:14.163908+00
tofu	$2b$12$9AmzhUVyErniAJEdIyg3XOC3WPgXClEZTabA6LdnFL1NmTUr6XXBS	\N	store_owner	0	\N	2026-12-02 17:24:15.925006+00
14	$2b$12$T3iv1kQutBKT/m8woOguOeiMLysW67JJgjU1elkTpd4a1ldELbePy	\N	normal_user	0	\N	2026-12-09 16:47:01.820264+00
13	$2b$12$8ibGS93aDQ/Z3ni/JmksnuRFg1y4dJevJq04fPLtwsRAbYi.ayWU.	\N	normal_user	0	\N	2026-12-09 16:46:34.65348+00
11	$2b$12$dA7IdNqAOOrv07SIPc7hE.tyyN5/Hypuic7BJBU7wysov8P2.j0ua	\N	normal_user	0	\N	2026-12-09 16:45:59.015475+00
10	$2b$12$K6xmYaA.x6OC/Jir7Jt89elvcVoI7oQyZDOSkJNWYwuaBC.eoNkXu	\N	normal_user	0	\N	2026-12-09 16:45:36.865234+00
15	$2b$12$/xKKFYPVhSNfiTi9wmCibus0iPwm5dOE4AYHm0rhX2AG1.1ttDI/2	\N	normal_user	0	\N	2026-12-09 16:51:30.246671+00
123	$2b$12$XJ/EkVJnB314GAaOT9SU9OOgMjOESMGXojirZQdHQjMWfHwPHw7MO	\N	normal_user	0	\N	2026-12-09 16:46:17.387193+00
gay1	$2b$12$XjQLWHzPKfpl22ylxIVqwO.y.mT2Cp7m5uisq8cb51KiGHBLeuqK2	\N	normal_user	0	\N	2026-12-09 16:56:14.697164+00
onemuday	$2b$12$itsiu0qMUkyPJNJ.GTHP4eOO2LoCKdokXz1Z.lyyyHpT2.o3CNI5K	\N	store_owner	0	\N	2026-12-12 17:37:12.484057+00
50lan	$2b$12$nyla9saQtXy37PCaMRkYPOLt.0B7aohnA9aQFeYZyewc05/OYNnAq	\N	normal_user	0	\N	2026-12-12 17:49:43.080904+00
fiftylan	$2b$12$1bGAFkQ26sOnAlfdw.qsXuyvpmmC5/fa3IRy2c.umdt9kGCkBigj6	\N	store_owner	0	\N	2026-12-12 17:49:57.182165+00
string	$2b$12$m7A/V0sN.oXBK65yYQqBCeLbai7y5xPDD8uFOMTHG7XU8Fof67Zba	string	store_owner	0	\N	2026-12-02 16:04:15.113742+00
\.


--
-- Name: products_product_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.products_product_id_seq', 159, true);


--
-- Name: stores_store_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.stores_store_id_seq', 9, true);


--
-- Name: brands brands_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.brands
    ADD CONSTRAINT brands_pkey PRIMARY KEY (brand_name);


--
-- Name: categories categories_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT categories_pkey PRIMARY KEY (category_name);


--
-- Name: cities cities_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.cities
    ADD CONSTRAINT cities_pkey PRIMARY KEY (city_name);


--
-- Name: districts districts_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.districts
    ADD CONSTRAINT districts_pkey PRIMARY KEY (city_name, district_name);


--
-- Name: ip_rate_limits ip_rate_limits_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ip_rate_limits
    ADD CONSTRAINT ip_rate_limits_pkey PRIMARY KEY (ip_address);


--
-- Name: product_categories product_categories_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.product_categories
    ADD CONSTRAINT product_categories_pkey PRIMARY KEY (product_id, category_name);


--
-- Name: product_ratings product_ratings_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.product_ratings
    ADD CONSTRAINT product_ratings_pkey PRIMARY KEY (user_id, store_id, product_id);


--
-- Name: products products_brand_name_product_name_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_brand_name_product_name_key UNIQUE (brand_name, product_name);


--
-- Name: products products_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_pkey PRIMARY KEY (product_id);


--
-- Name: store_monthly_views store_monthly_views_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.store_monthly_views
    ADD CONSTRAINT store_monthly_views_pkey PRIMARY KEY (store_id, year_month);


--
-- Name: store_products store_products_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.store_products
    ADD CONSTRAINT store_products_pkey PRIMARY KEY (store_id, product_id);


--
-- Name: stores stores_brand_name_city_name_district_name_store_name_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.stores
    ADD CONSTRAINT stores_brand_name_city_name_district_name_store_name_key UNIQUE (brand_name, city_name, district_name, store_name);


--
-- Name: stores stores_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.stores
    ADD CONSTRAINT stores_pkey PRIMARY KEY (store_id);


--
-- Name: user_favorites user_favorites_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_favorites
    ADD CONSTRAINT user_favorites_pkey PRIMARY KEY (user_id, store_id, product_id);


--
-- Name: users users_bind_email_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_bind_email_key UNIQUE (bind_email);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (user_id);


--
-- Name: idx_monthly_views_rank; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_monthly_views_rank ON public.store_monthly_views USING btree (year_month, view_count DESC) INCLUDE (store_id);


--
-- Name: idx_product_categories_cat_prod; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_product_categories_cat_prod ON public.product_categories USING btree (category_name, product_id);


--
-- Name: idx_products_brand; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_products_brand ON public.products USING btree (brand_name);


--
-- Name: idx_products_name_trgm; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_products_name_trgm ON public.products USING gin (product_name public.gin_trgm_ops);


--
-- Name: idx_ratings_store_prod_score; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_ratings_store_prod_score ON public.product_ratings USING btree (store_id, product_id) INCLUDE (score);


--
-- Name: idx_ratings_updated_prod_score; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_ratings_updated_prod_score ON public.product_ratings USING btree (updated_at DESC, product_id) INCLUDE (score);


--
-- Name: idx_store_products_prod_store; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_store_products_prod_store ON public.store_products USING btree (product_id, store_id) WHERE (is_available = true);


--
-- Name: idx_store_products_store_cover; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_store_products_store_cover ON public.store_products USING btree (store_id) INCLUDE (product_id, sell_price, is_available);


--
-- Name: idx_stores_loc_cover; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_stores_loc_cover ON public.stores USING btree (city_name, district_name) INCLUDE (store_id, brand_name, store_name, operating_status);


--
-- Name: idx_stores_owner; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_stores_owner ON public.stores USING btree (owner_id);


--
-- Name: districts districts_city_name_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.districts
    ADD CONSTRAINT districts_city_name_fkey FOREIGN KEY (city_name) REFERENCES public.cities(city_name) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: product_categories product_categories_category_name_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.product_categories
    ADD CONSTRAINT product_categories_category_name_fkey FOREIGN KEY (category_name) REFERENCES public.categories(category_name) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: product_categories product_categories_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.product_categories
    ADD CONSTRAINT product_categories_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(product_id) ON DELETE CASCADE;


--
-- Name: product_ratings product_ratings_store_id_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.product_ratings
    ADD CONSTRAINT product_ratings_store_id_product_id_fkey FOREIGN KEY (store_id, product_id) REFERENCES public.store_products(store_id, product_id) ON DELETE CASCADE;


--
-- Name: product_ratings product_ratings_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.product_ratings
    ADD CONSTRAINT product_ratings_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: products products_brand_name_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_brand_name_fkey FOREIGN KEY (brand_name) REFERENCES public.brands(brand_name) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: store_monthly_views store_monthly_views_store_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.store_monthly_views
    ADD CONSTRAINT store_monthly_views_store_id_fkey FOREIGN KEY (store_id) REFERENCES public.stores(store_id) ON DELETE CASCADE;


--
-- Name: store_products store_products_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.store_products
    ADD CONSTRAINT store_products_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(product_id) ON DELETE CASCADE;


--
-- Name: store_products store_products_store_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.store_products
    ADD CONSTRAINT store_products_store_id_fkey FOREIGN KEY (store_id) REFERENCES public.stores(store_id) ON DELETE CASCADE;


--
-- Name: stores stores_brand_name_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.stores
    ADD CONSTRAINT stores_brand_name_fkey FOREIGN KEY (brand_name) REFERENCES public.brands(brand_name) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: stores stores_city_name_district_name_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.stores
    ADD CONSTRAINT stores_city_name_district_name_fkey FOREIGN KEY (city_name, district_name) REFERENCES public.districts(city_name, district_name) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: stores stores_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.stores
    ADD CONSTRAINT stores_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(user_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: user_favorites user_favorites_store_id_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_favorites
    ADD CONSTRAINT user_favorites_store_id_product_id_fkey FOREIGN KEY (store_id, product_id) REFERENCES public.store_products(store_id, product_id) ON DELETE CASCADE;


--
-- Name: user_favorites user_favorites_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_favorites
    ADD CONSTRAINT user_favorites_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: brands; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.brands ENABLE ROW LEVEL SECURITY;

--
-- Name: categories; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.categories ENABLE ROW LEVEL SECURITY;

--
-- Name: cities; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.cities ENABLE ROW LEVEL SECURITY;

--
-- Name: districts; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.districts ENABLE ROW LEVEL SECURITY;

--
-- Name: ip_rate_limits; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.ip_rate_limits ENABLE ROW LEVEL SECURITY;

--
-- Name: product_categories; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.product_categories ENABLE ROW LEVEL SECURITY;

--
-- Name: product_ratings; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.product_ratings ENABLE ROW LEVEL SECURITY;

--
-- Name: products; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;

--
-- Name: store_monthly_views; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.store_monthly_views ENABLE ROW LEVEL SECURITY;

--
-- Name: store_products; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.store_products ENABLE ROW LEVEL SECURITY;

--
-- Name: stores; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.stores ENABLE ROW LEVEL SECURITY;

--
-- Name: user_favorites; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.user_favorites ENABLE ROW LEVEL SECURITY;

--
-- Name: users; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;

--
-- Name: SCHEMA public; Type: ACL; Schema: -; Owner: pg_database_owner
--

GRANT USAGE ON SCHEMA public TO postgres;
GRANT USAGE ON SCHEMA public TO anon;
GRANT USAGE ON SCHEMA public TO authenticated;
GRANT USAGE ON SCHEMA public TO service_role;


--
-- Name: TABLE brands; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.brands TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.brands TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.brands TO service_role;


--
-- Name: TABLE categories; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.categories TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.categories TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.categories TO service_role;


--
-- Name: TABLE cities; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.cities TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.cities TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.cities TO service_role;


--
-- Name: TABLE districts; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.districts TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.districts TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.districts TO service_role;


--
-- Name: TABLE ip_rate_limits; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.ip_rate_limits TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.ip_rate_limits TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.ip_rate_limits TO service_role;


--
-- Name: TABLE product_categories; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.product_categories TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.product_categories TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.product_categories TO service_role;


--
-- Name: TABLE product_ratings; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.product_ratings TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.product_ratings TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.product_ratings TO service_role;


--
-- Name: TABLE products; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.products TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.products TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.products TO service_role;


--
-- Name: TABLE store_monthly_views; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.store_monthly_views TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.store_monthly_views TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.store_monthly_views TO service_role;


--
-- Name: TABLE store_products; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.store_products TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.store_products TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.store_products TO service_role;


--
-- Name: TABLE stores; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.stores TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.stores TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.stores TO service_role;


--
-- Name: TABLE user_favorites; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.user_favorites TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.user_favorites TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.user_favorites TO service_role;


--
-- Name: TABLE users; Type: ACL; Schema: public; Owner: postgres
--

GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.users TO anon;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.users TO authenticated;
GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLE public.users TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: public; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO postgres;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: public; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: public; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO postgres;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: public; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: public; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT REFERENCES,TRIGGER,TRUNCATE,MAINTAIN ON TABLES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: public; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO service_role;


--
-- PostgreSQL database dump complete
--

\unrestrict BQb1eaFsm0rClV6SToJbaIdx4AscjVSpuRjB1v3vCWNmQWzG34guGU6GkGRj0cQ

