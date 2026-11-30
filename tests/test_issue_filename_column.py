"""Issues tab: the file column reads Location, and the table header sits beside Status.
The size column, immediately to the right of File, is that file's size on disk."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import mylar
from mylar import db, webserve


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def issues(monkeypatch, tmp_path):
    monkeypatch.setattr(mylar, 'DATA_DIR', str(tmp_path), raising=False)
    monkeypatch.setattr(mylar, 'CONFIG', SimpleNamespace(MULTIPLE_DEST_DIRS=None), raising=False)
    d = db.DBConnection()
    d.action('CREATE TABLE comics (ComicID TEXT, ComicLocation TEXT)')
    d.action('CREATE TABLE issues (IssueID TEXT, ComicName TEXT, IssueName TEXT, Issue_Number TEXT, Status TEXT, '
             'ComicID TEXT, ReleaseDate TEXT, Location TEXT, IssueDate TEXT, DigitalDate TEXT, Int_IssueNumber INT, '
             'ComicSize TEXT, AltIssueNumber TEXT)')
    d.action('INSERT INTO comics (ComicID, ComicLocation) VALUES (?, ?)', ['4050-1', str(tmp_path)])
    rows = [
        ('i1', '1', 1, 'Wanted', None),
        ('i2', '2', 2, 'Downloaded', 'annuals/Saga 002 (2012).cbz'),
        ('i3', '3', 3, 'Downloaded', 'Saga 003 (2012).cbz'),
    ]
    for issueid, number, n, status, location in rows:
        d.action('INSERT INTO issues (IssueID, ComicName, IssueName, Issue_Number, Status, ComicID, ReleaseDate, '
                 'Location, IssueDate, DigitalDate, Int_IssueNumber, ComicSize, AltIssueNumber) '
                 'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                 [issueid, 'Saga', 'Name ' + number, number, status, '4050-1', '2012-0%s-01' % number,
                  location, '2012-0%s-01' % number, '0000-00-00', n, '1200', None])
    return webserve.WebInterface()


def load(ui, **kwargs):
    params = dict(iDisplayStart=0, iDisplayLength=-1, iSortCol_0='1', sSortDir_0='desc', sSearch='')
    params.update(kwargs)
    return json.loads(ui.loadIssueDetails('4050-1', **params))['aaData']


@pytest.mark.unit
def test_location_stays_in_the_column_the_file_name_reads(issues):
    rows = {r[4]: r for r in load(issues)}
    assert rows['i1'][5] is None
    assert rows['i2'][5] == 'annuals/Saga 002 (2012).cbz'
    assert rows['i3'][5] == 'Saga 003 (2012).cbz'


@pytest.mark.unit
def test_filter_matches_the_file_name(issues):
    found = load(issues, sSearch='Saga 002')
    assert [r[4] for r in found] == ['i2']


@pytest.mark.unit
def test_file_column_sorts_by_location(issues):
    asc = [r[4] for r in load(issues, iSortCol_0='5', sSortDir_0='asc')]
    assert asc == ['i1', 'i2', 'i3']


def write_issue(tmp_path, location, size):
    path = tmp_path / location
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'x' * size)
    return path


@pytest.mark.unit
def test_size_labels():
    assert webserve.file_size_label(None) == ''
    assert webserve.file_size_label(0) == '0 B'
    assert webserve.file_size_label(1023) == '1023 B'
    assert webserve.file_size_label(1024) == '1 KB'
    assert webserve.file_size_label(1024 * 1024) == '1.0 MB'
    assert webserve.file_size_label(int(2.5 * 1024 * 1024)) == '2.5 MB'
    assert webserve.file_size_label(1024 ** 3) == '1.0 GB'


@pytest.mark.unit
def test_size_is_the_file_on_disk_and_empty_without_one(issues, tmp_path):
    write_issue(tmp_path, 'Saga 003 (2012).cbz', 2048)
    rows = {r[4]: r for r in load(issues)}
    assert rows['i1'][13] == ''                 # no Location
    assert rows['i2'][13] == ''                 # Location set, file not on disk
    assert rows['i3'][13] == '2 KB'
    assert rows['i3'][5] == 'Saga 003 (2012).cbz'
    assert rows['i3'][6] != '2 KB'              # ComicSize stays the stored value, not the disk size


@pytest.mark.unit
def test_filter_matches_the_size(issues, tmp_path):
    write_issue(tmp_path, 'Saga 003 (2012).cbz', 2048)
    write_issue(tmp_path, 'annuals/Saga 002 (2012).cbz', 3 * 1024 * 1024)
    found = load(issues, sSearch='3.0 MB')
    assert [r[4] for r in found] == ['i2']


@pytest.mark.unit
def test_size_column_sorts_by_bytes(issues, tmp_path):
    write_issue(tmp_path, 'Saga 003 (2012).cbz', 100)
    write_issue(tmp_path, 'annuals/Saga 002 (2012).cbz', 5000)
    asc = [r[4] for r in load(issues, iSortCol_0='6', sSortDir_0='asc')]
    desc = [r[4] for r in load(issues, iSortCol_0='6', sSortDir_0='desc')]
    assert asc == ['i1', 'i3', 'i2']
    assert desc == ['i2', 'i3', 'i1']


@pytest.mark.unit
def test_size_reads_the_secondary_folder(issues, tmp_path, monkeypatch):
    extra = tmp_path / 'more'
    (extra / tmp_path.name).mkdir(parents=True)
    (extra / tmp_path.name / 'Saga 003 (2012).cbz').write_bytes(b'x' * 4096)
    monkeypatch.setattr(mylar, 'CONFIG', SimpleNamespace(MULTIPLE_DEST_DIRS=str(extra)), raising=False)
    rows = {r[4]: r for r in load(issues)}
    assert rows['i3'][13] == '4 KB'


@pytest.mark.unit
def test_issues_table_header_puts_size_beside_file():
    html = (ROOT / 'data/interfaces/default/comicdetails_update.html').read_text(encoding='utf-8')
    block = html[html.index('id="issue_table"'):html.index('id="annual_table"')]
    assert block.index('id="status"') < block.index('id="filename">File') < block.index('id="filesize">Size') < block.index('id="options"')
    assert 'function issueFileName(loc)' in html
    assert 'issueFileName(full[5])' in html
    assert 'full[13]' in html and 'issue-size' in html
    annual = html[html.index('id="annual_table"'):html.index('</thead>', html.index('id="annual_table"'))]
    assert 'Size' not in annual and 'filesize' not in annual
    annual_js = html[html.index('"ajaxSource": "loadAnnualDetails"'):html.index('"rowGroup"')]
    assert "issueActions(full, 'a')" in annual_js
    assert 'issue-size' not in annual_js


def _css_without_comments(path):
    return re.sub(r'/\*.*?\*/', '', path.read_text(encoding='utf-8'), flags=re.S)


@pytest.mark.unit
def test_file_column_has_a_resize_handle():
    """The issues File header can be dragged wider. Annuals have no handle, and a name still ellipsizes until then."""
    html = (ROOT / 'data/interfaces/default/comicdetails_update.html').read_text(encoding='utf-8')
    block = html[html.index('id="issue_table"'):html.index('id="annual_table"')]
    file_th = block[block.index('id="filename"'):block.index('id="filesize"')]
    assert 'class="col-resize"' in file_th
    assert 'Resize the file column' in file_th
    assert file_th.index('File') < file_th.index('col-resize')
    annual = html[html.index('id="annual_table"'):html.index('</thead>', html.index('id="annual_table"'))]
    assert 'col-resize' not in annual
    fn = html[html.index('function bindFileColumnResize'):html.index('function issueStatus')]
    assert "getElementById('issue_table')" in fn
    assert 'annual' not in fn
    assert "--file-col" in fn and "is-file-sized" in fn
    css = _css_without_comments(ROOT / 'data/css/issuarr.css')
    default = re.search(r'#issue_table \.issue-file\s*\{([^}]*)\}', css).group(1)
    assert 'text-overflow: ellipsis' in default and 'max-width: 280px' in default
    assert 'cursor: col-resize' in css
    sized = re.search(r'#issue_table\.is-file-sized \.issue-file\s*\{([^}]*)\}', css)
    assert sized and 'max-width: 100%' in sized.group(1)
    assert 'var(--file-col)' in css
    assert '#annual_table .col-resize' not in css and '#annual_table .issue-file' not in css


@pytest.mark.unit
def test_every_issue_column_has_a_resize_handle():
    """Each issues column can be dragged. A handle click does not sort. Annuals have none.

    Store Date is the same heading rewritten on load. That rewrite keeps the handle.
    """
    html = (ROOT / 'data/interfaces/default/comicdetails_update.html').read_text(encoding='utf-8')
    block = html[html.index('id="issue_table"'):html.index('id="annual_table"')]
    header = block[block.index('<thead>'):block.index('</thead>')]
    columns = [
        ('id="select"', 'Resize the select column'),
        ('id="issuenumber"', 'Resize the issue number column'),
        ('id="issuename"', 'Resize the name column'),
        ('id="reldate"', 'Resize the date column'),
        ('id="status"', 'Resize the status column'),
        ('id="filename"', 'Resize the file column'),
        ('id="filesize"', 'Resize the size column'),
        ('id="options"', 'Resize the options column'),
    ]
    assert header.count('class="col-resize"') == len(columns)
    for i, (col_id, label) in enumerate(columns):
        start = header.index(col_id)
        end = header.index(columns[i + 1][0]) if i + 1 < len(columns) else len(header)
        cell = header[start:end]
        assert cell.count('class="col-resize"') == 1
        assert cell.index('col-resize') > cell.index('>')
        assert label in cell and 'role="separator"' in cell
        assert 'Drag to resize' in cell
    annual = html[html.index('id="annual_table"'):html.index('</thead>', html.index('id="annual_table"'))]
    assert 'col-resize' not in annual
    fn = html[html.index('function bindFileColumnResize'):html.index('function issueStatus')]
    assert "getElementById('issue_table')" in fn
    assert "querySelectorAll('thead th .col-resize')" in fn
    assert 'addEventListener(\'click\'' in fn and 'stopPropagation' in fn
    assert 'closest(\'.col-resize\')' in fn
    assert 'annual' not in fn
    assert '--file-col' in fn and 'is-file-sized' in fn and 'is-cols-locked' in fn
    for token in ('--select-col', '--num-col', '--name-col', '--date-col', '--status-col', '--size-col', '--options-col',
                  'is-select-sized', 'is-num-sized', 'is-name-sized', 'is-date-sized', 'is-status-sized', 'is-size-sized', 'is-options-sized'):
        assert token in fn
    css = _css_without_comments(ROOT / 'data/css/issuarr.css')
    assert 'table-layout: fixed' in css and 'var(--issue-table-width)' in css
    for token in ('--select-col', '--num-col', '--name-col', '--date-col', '--status-col', '--file-col', '--size-col', '--options-col'):
        assert 'var(%s)' % token in css
    assert '#annual_table .col-resize' not in css
    heading = html[html.index('function issueDateHeading'):html.index('function display_date')]
    assert "label === 'Store Date'" in heading
    assert 'class="col-resize"' in heading and 'role="separator"' in heading
    assert 'Resize the ' in heading and 'store date column' in heading
    assert 'Drag to resize the ' in heading
    show = html[html.index('function display_date'):html.index('function fix_cv_removed')]
    assert "issueDateHeading('Store Date')" in show
    assert "issueDateHeading('Cover Date')" in show
    assert show.index("issueDateHeading('Store Date')") < show.index('bindFileColumnResize()')
    annual_sets = [line for line in show.splitlines() if '$(annual_item).html(' in line]
    assert annual_sets == ["                $(annual_item).html('Cover Date');",
                           "                $(annual_item).html('Store Date');"]
    assert 'col-resize' not in '\n'.join(annual_sets)
