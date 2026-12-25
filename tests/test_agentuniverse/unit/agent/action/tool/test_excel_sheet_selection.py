#!/usr/bin/env python3
# -*- coding:utf-8 -*-

"""Worksheet selection by the Excel tool's public read operation."""

import json

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference

from agentuniverse.agent.action.tool.common_tool.excel_tool import ExcelTool


def test_read_defaults_to_first_worksheet_when_another_is_active(tmp_path):
    path = tmp_path / "orders.xlsx"
    workbook = Workbook()
    orders = workbook.active
    orders.title = "Orders"
    orders.append(["orders"])
    orders.append([5])
    archive = workbook.create_sheet("Archive")
    archive.append(["archive"])
    workbook.active = archive
    workbook.save(path)
    workbook.close()

    tool = ExcelTool()
    result = json.loads(tool.execute(str(path), "read", max_rows=1))
    assert result["status"] == "success"
    assert result["sheet_name"] == "Orders"
    assert result["data"] == [["orders"]]

    named = json.loads(tool.execute(str(path), "read", sheet_name="Archive"))
    assert named["status"] == "success"
    assert named["sheet_name"] == "Archive"
    assert named["data"] == [["archive"]]


def test_read_uses_first_worksheet_after_chart_tab(tmp_path):
    path = tmp_path / "report.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append([7])
    chart = BarChart()
    chart.add_data(Reference(sheet, min_col=1, min_row=1, max_row=1))
    workbook.create_chartsheet("Overview", index=0).add_chart(chart)
    workbook.active = 0
    workbook.save(path)
    workbook.close()

    result = json.loads(ExcelTool().execute(str(path), "read"))
    assert result["status"] == "success"
    assert result["sheet_name"] == "Sales"
    assert result["data"] == [[7]]
