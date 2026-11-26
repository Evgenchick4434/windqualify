import unittest
from datetime import date, datetime, timedelta, timezone

from wqcore import analytics as an


def make_rows(start: datetime, n: int, **const) -> list[dict]:
    base = {"temperature_2m": 10.0, "dew_point_2m": 5.0, "precipitation": 0.0, "pressure_msl": 1013.0,
            "wind_speed_10m": 3.0, "wind_direction_10m": 270.0, "wind_gusts_10m": 5.0, "cloud_cover": 50.0,
            "visibility": 20000.0, "weather_code": 0, "is_day": 1, "snow_depth": 0.0, "soil_temperature_0cm": 8.0}
    base.update(const)
    return [{"time": start + timedelta(hours=i), **base} for i in range(n)]


class AqiTest(unittest.TestCase):
    def test_pm25_breakpoints(self):
        self.assertEqual(an.us_aqi({"pm2_5": 0})[0], 0)
        self.assertEqual(an.us_aqi({"pm2_5": 9.0})[0], 50)
        self.assertEqual(an.us_aqi({"pm2_5": 12.0})[0], 56)
        self.assertEqual(an.us_aqi({"pm2_5": 35.4})[0], 100)
        self.assertEqual(an.us_aqi({"pm2_5": 35.49})[0], 100)
        self.assertEqual(an.us_aqi({"pm2_5": 55.5})[0], 151)
        self.assertEqual(an.us_aqi({"pm2_5": 1000})[0], 500)

    def test_main_pollutant_and_gas_conversion(self):
        aqi, main = an.us_aqi({"pm2_5": 2, "no2": 100 * 46.01 / 24.45 + 0.01, "co": 100})
        self.assertEqual((aqi, main), (100, "no2"))
        self.assertEqual(an.us_aqi({}), (None, None))

    def test_status_has_no_gaps(self):
        self.assertEqual(an.aqi_status(50)["level"], "good")
        self.assertEqual(an.aqi_status(51)["text"], "приемлемое")
        self.assertIn("чувствительных", an.aqi_status(150)["text"])
        self.assertEqual(an.aqi_status(151)["text"], "нездоровое")
        self.assertIn("опасное", an.aqi_status(301)["text"])
        self.assertEqual(an.aqi_status(None)["level"], "none")


class WeatherMathTest(unittest.TestCase):
    def test_dew_point(self):
        self.assertAlmostEqual(an.dew_point(20, 100), 20, places=1)
        self.assertAlmostEqual(an.dew_point(20, 50), 9.3, delta=0.2)
        self.assertIsNone(an.dew_point(20, 0))

    def test_signed_and_seasons(self):
        self.assertEqual(an.signed(-0.4), "0")
        self.assertEqual(an.signed(3.6), "+4")
        self.assertEqual(an.signed(-2.5), "-2")
        self.assertEqual(an.northern_month(10, 54), 10)
        self.assertEqual(an.northern_month(4, -33), 10)

    def test_wind_direction(self):
        self.assertEqual(an.wind_direction_text(0), "С ⬆️")
        self.assertEqual(an.wind_direction_text(359), "С ⬆️")
        self.assertEqual(an.wind_direction_text(119), "ЮВ ↘️")
        self.assertEqual(an.wind_direction_short(119), "ЮВ")
        self.assertAlmostEqual(an.mean_wind_direction([1, 1], [350, 10]), 0, delta=0.01)

    def test_sea_wind_note(self):
        self.assertIn("Балтики", an.sea_wind_note(270))
        self.assertIn("материка", an.sea_wind_note(120))
        self.assertTrue(an.in_kaliningrad_region(54.71, 20.51))
        self.assertFalse(an.in_kaliningrad_region(55.75, 37.62))

    def test_weather_text(self):
        self.assertEqual(an.weather_text(0), "ясно")
        self.assertEqual(an.weather_text(None), "")


class NesterovTest(unittest.TestCase):
    def day(self, t13, td13, precip=0.0, snow=0.0):
        return {"t13": t13, "td13": td13, "precip": precip, "snow13": snow}

    def test_accumulates_and_resets(self):
        d0 = date(2026, 7, 1)
        days = {d0: self.day(25, 10), d0 + timedelta(1): self.day(25, 10),
                d0 + timedelta(2): self.day(25, 10, precip=5), d0 + timedelta(3): self.day(20, 10)}
        s = an.nesterov(days)
        self.assertEqual(s[d0], (375, 1))
        self.assertEqual(s[d0 + timedelta(1)], (750, 2))
        self.assertEqual(s[d0 + timedelta(2)], (0, 0))
        self.assertEqual(s[d0 + timedelta(3)], (200, 1))

    def test_cold_and_snow_do_not_add(self):
        d0 = date(2026, 1, 1)
        s = an.nesterov({d0: self.day(-5, -8), d0 + timedelta(1): self.day(2, 0, snow=0.1)})
        self.assertEqual(s[d0][0], 0)
        self.assertEqual(s[d0 + timedelta(1)], (0, 0))

    def test_classes(self):
        self.assertEqual(an.fire_class(0)["cls"], "I")
        self.assertEqual(an.fire_class(300)["cls"], "I")
        self.assertEqual(an.fire_class(301)["cls"], "II")
        self.assertEqual(an.fire_class(4000)["level"], "serious")
        self.assertEqual(an.fire_class(10001)["cls"], "V")


class ForecastRulesTest(unittest.TestCase):
    start = datetime(2026, 10, 20, 0, 0)

    def test_daily_summary(self):
        rows = make_rows(self.start, 48)
        rows[13]["temperature_2m"] = 15
        rows[5]["precipitation"] = 2.5
        d = an.daily_summary(rows)[self.start.date()]
        self.assertEqual(d["t13"], 15)
        self.assertEqual(d["tmax"], 15)
        self.assertEqual(d["precip"], 2.5)
        self.assertAlmostEqual(d["wind_dir"], 270, delta=0.01)

    def test_daily_rows(self):
        meteo = {"daily": {"time": ["2026-10-20", "2026-10-21"], "weather_code": [3, 61],
                           "sunrise": ["2026-10-20T07:40", "2026-10-21T07:42"]}}
        rows = an.daily_rows(meteo)
        self.assertEqual(rows[date(2026, 10, 21)]["weather_code"], 61)
        self.assertEqual(an.daily_rows({}), {})

    def test_stagnation(self):
        self.assertEqual(an.stagnation({"wind_mean": 1.5, "pressure_mean": 1025})["name"], "высокий")
        self.assertEqual(an.stagnation({"wind_mean": 2.3, "pressure_mean": 1000})["name"], "умеренный")
        self.assertEqual(an.stagnation({"wind_mean": 6, "pressure_mean": 1030})["level"], "good")

    def test_fog(self):
        rows = make_rows(self.start, 5, temperature_2m=5, dew_point_2m=4.5, wind_speed_10m=1)
        self.assertEqual(len(an.fog_hours(rows)), 5)
        self.assertEqual(an.fog_hours(make_rows(self.start, 5)), [])
        self.assertTrue(an.fog_now(5, 98, 1, None))
        self.assertFalse(an.fog_now(15, 50, 1, 10000))

    def test_frost(self):
        self.assertIsNone(an.frost_risk(make_rows(self.start, 24)))
        rows = make_rows(self.start, 24)
        rows[4]["temperature_2m"] = -0.5
        rows[6]["temperature_2m"] = -1.5
        frost = an.frost_risk(rows)
        self.assertEqual((frost["kind"], frost["t"], frost["time"]), ("заморозок в воздухе", -1.5, rows[4]["time"]))
        rows = make_rows(self.start, 24)
        rows[4]["soil_temperature_0cm"] = -0.5
        self.assertEqual(an.frost_risk(rows)["kind"], "заморозок на почве")
        rows = make_rows(self.start, 24)
        rows[3].update(temperature_2m=2, cloud_cover=0, wind_speed_10m=0, is_day=0)
        self.assertIn("ясная тихая ночь", an.frost_risk(rows)["kind"])
        self.assertEqual(an.frost_risk(make_rows(self.start, 24, temperature_2m=-10))["kind"], "мороз весь период")

    def test_ice(self):
        rows = make_rows(self.start, 48)
        self.assertIsNone(an.ice_risk(rows, 0))
        rows[10].update(weather_code=66)
        self.assertIn("ледяной дождь", an.ice_risk(rows, 0)[0])
        rows = make_rows(self.start, 48, temperature_2m=3)
        rows[5]["precipitation"] = 1.0
        rows[8]["temperature_2m"] = -2
        kind, t = an.ice_risk(rows, 0)
        self.assertIn("подмерзают", kind)
        self.assertEqual(t, rows[8]["time"])

    def test_work_windows(self):
        rows = make_rows(self.start, 72, wind_speed_10m=2)
        for r in rows:
            r["is_day"] = 1 if 9 <= r["time"].hour < 18 else 0
        rows[33]["precipitation"] = 1.0
        wins = an.work_windows(rows, 0)
        self.assertEqual(wins[0], (self.start.replace(hour=9), self.start.replace(hour=18)))
        self.assertTrue(all(not (a <= rows[33]["time"] < b) for a, b in wins))
        self.assertEqual(an.work_windows(make_rows(self.start, 72, wind_speed_10m=6), 0), [])

    def test_planting(self):
        rows = make_rows(self.start, 72)
        rows[30]["temperature_2m"] = -1
        rows[3]["temperature_2m"] = -2
        days = an.daily_summary(rows)
        res = an.planting_days(days, sorted(days))
        self.assertEqual(res[0][2], ["заморозок ночью"])
        self.assertTrue(res[1][1])
        self.assertTrue(res[2][1])
        self.assertIn("осень", an.planting_season(10, 54)["text"])
        self.assertIn("весна", an.planting_season(10, -33)["text"])

    def test_pressure_change(self):
        rows = make_rows(self.start, 72)
        for i, r in enumerate(rows):
            r["pressure_msl"] = 1000 + i * 0.5
        self.assertEqual(an.change(rows, 24, "pressure_msl", 24), 12)
        self.assertEqual(an.change(rows, 24, "pressure_msl", -24), 12)
        self.assertIsNone(an.change(rows, 60, "pressure_msl", 24))
        self.assertEqual(an.pressure_load(12)["level"], "critical")
        self.assertEqual(an.pressure_load(-3)["name"], "спокойно")

    def test_aqi_by_day(self):
        t0 = int(datetime(2026, 10, 20, 0, 0, tzinfo=timezone.utc).timestamp())
        fc = [{"dt": t0 + h * 3600, "components": {"pm2_5": 40 if h == 30 else 5}} for h in range(96)]
        res = an.aqi_by_day(fc, 7200, datetime(2026, 10, 20, 10, 0))
        self.assertEqual([d for d, _, _ in res], [date(2026, 10, 20), date(2026, 10, 21), date(2026, 10, 22)])
        self.assertGreater(res[1][1], 100)
        self.assertEqual(res[1][2], "pm2_5")


class WaterAndPollenTest(unittest.TestCase):
    def test_bloom(self):
        self.assertEqual(an.bloom_risk(14, 2, 10)["name"], "низкий")
        self.assertEqual(an.bloom_risk(21, 2, 10)["level"], "critical")
        self.assertEqual(an.bloom_risk(19, 8, 90)["name"], "умеренный")
        self.assertIsNone(an.bloom_risk(None, 2, 10))

    def test_swim(self):
        ok = an.swim_advice(22, 0.3, 25, 7, 54, "низкий")
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["reasons"], [])
        self.assertIn("холодная вода (14 °C)", an.swim_advice(14, 0.3, 25, 7, 54, "низкий")["reasons"])
        self.assertIn("вне купального сезона (июнь–август)", an.swim_advice(22, 0.3, 25, 10, 54, "низкий")["reasons"])
        self.assertFalse(an.swim_advice(22, 2.0, 25, 7, 54, "низкий")["ok"])

    def test_pollen(self):
        t0 = datetime(2026, 5, 1, 0, 0)
        times = [(t0 + timedelta(hours=i)).isoformat(timespec="minutes") for i in range(48)]
        p = {"hourly": {"time": times, "birch_pollen": [150.0] * 48, "grass_pollen": [0.0] * 48,
                        "ragweed_pollen": [None] * 48}}
        res = {x["name"]: x["level_name"] for x in an.pollen_levels(p, t0)}
        self.assertEqual(res["берёза"], "высокий")
        self.assertEqual(res["злаки"], "нет")
        self.assertNotIn("амброзия", res)
        self.assertIsNone(an.pollen_levels({"hourly": {"time": times, "birch_pollen": [None] * 48}}, t0))

    def test_pdk_and_sources(self):
        rows = {r["key"]: r for r in an.pdk_table({"pm2_5": 80, "no2": 250})}
        self.assertAlmostEqual(rows["pm2_5"]["ratio"], 0.5)
        self.assertEqual(rows["pm2_5"]["level"], "warning")
        self.assertEqual(rows["no2"]["level"], "critical")
        src = " ".join(x["text"] for x in an.pollution_sources({"pm2_5": 60, "pm10": 70, "no2": 60, "so2": 30}, stagnant=True))
        self.assertIn("автотранспорт", src)
        self.assertIn("угля", src)
        self.assertIn("горение", src)
        self.assertIn("накапливаются", src)
        self.assertEqual(an.pollution_sources({"pm2_5": 3, "pm10": 5, "no2": 5}), [])


if __name__ == "__main__":
    unittest.main()
