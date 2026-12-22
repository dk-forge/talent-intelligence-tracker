"""Exercise the real CSV handler, including its header and row writer."""
import csv
import io
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("php"), reason="requires PHP CLI")
def test_csv_download_has_no_php_diagnostics():
    # PHP 8.4 emits a deprecation for each fputcsv call without an escape
    # argument. On hosts displaying errors those messages become CSV rows.
    result = subprocess.run(
        ["php", "-d", "error_reporting=-1", "-d", "display_errors=stderr",
         "-d", "log_errors=0"],
        cwd=Path(__file__).resolve().parents[1],
        input=b"""<?php
define('ABSPATH', __DIR__);
function add_action(...$args) {}
function nocache_headers() {}
function wp_unslash($params) { return $params; }
function tit_build_where() { return '1'; }
function tit_table_name() { return 'fixture'; }
class WP_REST_Request {
    function set_query_params($params) {}
}
$wpdb = new class {
    function prepare() {}
    function get_results() {
        return [new class {
            public $row_id = 1;
            public $company = 'Demo, "Inc."';
            function __get($key) { return ''; }
        }];
    }
};
require 'wordpress-plugin/talent-intelligence-tracker/includes/export.php';
tit_export_csv();
""",
        capture_output=True,
        check=True,
    )
    assert not result.stderr, result.stderr.decode()
    fields, record = csv.reader(io.StringIO(result.stdout.decode("utf-8-sig")), strict=True)
    assert len(record) == len(fields)
    assert record[fields.index("company")] == 'Demo, "Inc."'
