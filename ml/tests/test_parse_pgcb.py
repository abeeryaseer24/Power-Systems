"""The stdlib-only parser for PGCB daily reports (ml/parse_pgcb.py), on small made-up sheets."""
import pytest

import parse_pgcb as P


def test_column_letters_to_numbers():
    assert P.col_index('A') == 1
    assert P.col_index('Z') == 26
    assert P.col_index('AA') == 27
    assert P.col_index('AZ') == 52


def test_num_reads_the_first_number_in_a_cell():
    assert P.num('1,234.5 MW') == 1234.5
    assert P.num('-12') == -12.0
    assert P.num('3.2e2') == 320.0
    assert P.num('no data') is None
    assert P.num(None) is None


def test_date_of_reorders_day_month_year():
    assert P.date_of('Date : 5-3-2026') == '2026-03-05'
    assert P.date_of('21-11-2025 (Fri)') == '2025-11-21'
    assert P.date_of('nothing here') is None
    assert P.date_of(None) is None


def test_right_of_returns_cells_in_column_order():
    row = {'C': 'c', 'A': 'a', 'B': 'b', 'AA': 'aa'}
    assert P.right_of(row, 'A') == ['b', 'c', 'aa']


SHEET = {
    1: {'A': 'Date :', 'B': '12-1-2026'},
    2: {'A': 'Day Peak Generation', 'B': '14,100', 'C': '12:30'},
    3: {'A': 'Evening Peak Demand', 'B': '15,250', 'C': '19:00'},
    4: {'A': 'Energy Generated', 'B': '312.5'},
}


def test_find_locates_a_label():
    assert P.find(SHEET, r'^Evening Peak Demand') == (3, 'A')
    assert P.find(SHEET, r'^Missing label') == (None, None)


def test_value_after_picks_the_numeric_cell_to_the_right():
    assert P.value_after(SHEET, r'^Day Peak Generation') == 14100.0
    assert P.value_after(SHEET, r'^Missing') is None


def test_time_after_zero_pads_the_hour():
    sheet = {1: {'A': 'Peak', 'B': '7:05 pm'}}
    assert P.time_after(sheet, r'^Peak') == '07:05'
    assert P.time_after(SHEET, r'^Day Peak Generation') == '12:30'


def test_parse_p1_reads_the_peaks_and_the_date():
    d = P.parse_p1(SHEET)
    assert d['date'] == '2026-01-12'
    assert d['day_peak_gen'] == 14100.0 and d['day_peak_gen_t'] == '12:30'
    assert d['eve_peak_dem'] == 15250.0 and d['eve_peak_dem_t'] == '19:00'
    assert d['energy_gen_gwh'] == 312.5


def test_parse_p1_converts_old_reports_from_mwh_to_gwh():
    sheet = {1: {'A': 'Date :', 'B': '5-1-2025'}, 2: {'A': 'Energy Generated', 'B': '220,000'}}
    d = P.parse_p1(sheet)
    assert d['energy_gen_gwh'] == pytest.approx(220.0)
    assert d['energy_unit_fixed'] == 1


def test_parse_p1_without_a_date_returns_nothing():
    assert P.parse_p1({1: {'A': 'Energy Generated', 'B': '300'}}) is None


def test_parse_curve_handles_clock_and_fraction_times():
    lc = {
        1: {'A': 'Date', 'B': '3-2-2026'},
        2: {'A': '0:30', 'B': '100', 'C': '200', 'D': '300'},
        3: {'A': '0.5', 'B': '110', 'C': '210', 'D': '320'},   # 12:00 stored as a fraction of a day
    }
    day, rows = P.parse_curve(lc)
    assert day == '2026-02-03'
    assert [r['time'] for r in rows] == ['00:30', '12:00']
    assert rows[1]['total_mw'] == 320.0


def test_energy_in_mwh_is_rescaled_to_gwh():
    """Reports up to 22 January 2025 state energy in MWh; later ones in GWh."""
    old = {**SHEET, 1: {'A': 'Date :', 'B': '15-1-2025'}, 4: {'A': 'Energy Generated', 'B': '221,430'}}
    assert P.parse_p1(old)['energy_gen_gwh'] == pytest.approx(221.43)
    assert P.parse_p1(SHEET)['energy_gen_gwh'] == pytest.approx(312.5)
