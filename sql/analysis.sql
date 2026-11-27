-- Analysis queries on the warehouse. Run with:
--   sqlite3 data/warehouse.db < sql/analysis.sql

-- 1. Latest day: cities ranked from most to least polluted
SELECT c.name,
       d.date,
       f.pm25_avg,
       f.aqi_category,
       RANK() OVER (ORDER BY f.pm25_avg DESC) AS pollution_rank
FROM fact_daily_weather f
JOIN dim_city c USING (city_id)
JOIN dim_date d USING (date_id)
WHERE f.date_id = (SELECT MAX(date_id) FROM fact_daily_weather)
  AND f.pm25_avg IS NOT NULL;

-- 2. 7-day rolling average PM2.5 per city
SELECT c.name,
       d.date,
       f.pm25_avg,
       ROUND(AVG(f.pm25_avg) OVER (
           PARTITION BY f.city_id ORDER BY f.date_id
           ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS pm25_7day_avg
FROM fact_daily_weather f
JOIN dim_city c USING (city_id)
JOIN dim_date d USING (date_id)
ORDER BY c.name, d.date;

-- 3. Day-over-day change in max temperature
SELECT c.name,
       d.date,
       f.temp_max_c,
       ROUND(f.temp_max_c - LAG(f.temp_max_c) OVER (
           PARTITION BY f.city_id ORDER BY f.date_id), 1) AS change_vs_prev_day
FROM fact_daily_weather f
JOIN dim_city c USING (city_id)
JOIN dim_date d USING (date_id)
ORDER BY c.name, d.date;

-- 4. Days per AQI category for each city
SELECT c.name,
       f.aqi_category,
       COUNT(*) AS days
FROM fact_daily_weather f
JOIN dim_city c USING (city_id)
WHERE f.aqi_category IS NOT NULL
GROUP BY c.name, f.aqi_category
ORDER BY c.name, days DESC;

-- 5. Weekday vs weekend pollution
SELECT CASE d.is_weekend WHEN 1 THEN 'Weekend' ELSE 'Weekday' END AS day_type,
       ROUND(AVG(f.pm25_avg), 1) AS avg_pm25
FROM fact_daily_weather f
JOIN dim_date d USING (date_id)
GROUP BY d.is_weekend;

-- 6. Pipeline health: the last 10 runs
SELECT run_id, started_at, finished_at, status, rows_loaded, message
FROM pipeline_runs
ORDER BY run_id DESC
LIMIT 10;
