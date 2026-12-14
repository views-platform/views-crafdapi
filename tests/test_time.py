from views_crafdapi.time import date_to_month_id, month_id_to_date


class TestDateToMonthId:
    def test_base_year(self):
        assert date_to_month_id(1980, 1) == 1

    def test_base_year_december(self):
        assert date_to_month_id(1980, 12) == 12

    def test_second_year(self):
        assert date_to_month_id(1981, 1) == 13

    def test_known_date(self):
        assert date_to_month_id(2024, 12) == 540

    def test_roundtrip(self):
        mid = date_to_month_id(2023, 6)
        result = month_id_to_date(mid)
        assert result == "2023-06"


class TestMonthIdToDate:
    def test_id_1(self):
        assert month_id_to_date(1) == "1980-01"

    def test_id_12(self):
        assert month_id_to_date(12) == "1980-12"

    def test_id_13(self):
        assert month_id_to_date(13) == "1981-01"

    def test_known_id(self):
        assert month_id_to_date(540) == "2024-12"

    def test_leading_zero_month(self):
        assert month_id_to_date(3) == "1980-03"
