#! /usr/bin/env python3

import argparse
import tomllib
import textwrap
import shutil

import pandas as pd
import arxiv
import tqdm


def write_html(df, output):
    # https://qiita.com/TKfumi/items/05fc0208014a83fb8079
    scripts = """
    <link href="https://cdn.datatables.net/v/dt/jq-3.6.0/dt-1.13.4/datatables.min.css" rel="stylesheet"/>
    <script src="https://cdn.datatables.net/v/dt/jq-3.6.0/dt-1.13.4/datatables.min.js"></script>
    <script>$(document).ready(function() {$('.my-table').DataTable({});})</script>
    """

    html = df.to_html(classes='my-table')
    html = scripts + html
    with open(output, mode='w') as f:
        f.write(html)


def add_pre(settings: dict[str, dict[str, list[str]]],
            prefix1: str, prefix2: str, query: list[str]):
    if prefix1 not in settings:
        return
    stg = settings[prefix1]
    if 'words' not in stg:
        return
    if stg['words'] == []:
        return
    if 'and_or' in stg and stg['and_or'] == 'or':
        AO = ' OR '
    else:
        AO = ' AND '

    if prefix2 is None:
        tmpq = [f'"{item}"' for item in stg['words']]
    else:
        tmpq = [f'{prefix2}:"{item}"' for item in stg['words']]
    query.append('('+AO.join(tmpq)+')')


def main(args):
    # https://info.arxiv.org/help/api/user-manual.html#query_details
    with open(args.file, 'rb') as f:
        settings = tomllib.load(f)
    query = []
    if 'default' in settings and 'and_or' in settings['default']:
        if settings['default']['and_or'] == 'or':
            AO = ' OR '
        else:
            AO = ' AND '
    else:
        AO = ' AND '
    add_pre(settings, 'title', 'ti', query)
    add_pre(settings, 'author', 'au', query)
    add_pre(settings, 'abstract', 'abs', query)
    add_pre(settings, 'comment', 'co', query)
    add_pre(settings, 'journal_reference', 'jr', query)
    add_pre(settings, 'subject_category', 'cat', query)
    add_pre(settings, 'report_number', 'rn', query)
    add_pre(settings, 'keywords', None, query)
    que = AO.join(query)
    term_width = shutil.get_terminal_size().columns-5
    print('arXiv API query:')
    print('\n'.join(textwrap.wrap(que, width=term_width)))
    sort_method = {'relevance': arxiv.SortCriterion.Relevance,
                   'update': arxiv.SortCriterion.LastUpdatedDate,
                   'submit': arxiv.SortCriterion.SubmittedDate,
                   }
    if args.ascending:
        sort_order = arxiv.SortOrder.Ascending
    else:
        sort_order = arxiv.SortOrder.Descending
    client = arxiv.Client()
    search = arxiv.Search(query=que,
                          max_results=args.max_results,
                          sort_by=sort_method[args.sort],
                          sort_order=sort_order,
                          )
    results = client.results(search)

    urls = []
    titles = []
    authors = []
    for r in tqdm.tqdm(results):
        urls.append(r.entry_id)
        titles.append(r.title)
        authors.append(', '.join([au.name for au in r.authors]))
    df = pd.DataFrame(dict(url=urls,
                           title=titles,
                           authors=authors))
    htmlfile = 'output.html'
    write_html(df, htmlfile)
    print(f'saved file at {htmlfile}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
            description="Search papers in arXiv using arXiv API."
            " See https://info.arxiv.org/help/api/user-manual.html for details.")
    parser.add_argument('file', help='setting file (JSON)')
    parser.add_argument('-m', '--max_results', help='number of max results',
                        type=int, default=30)
    parser.add_argument('-s', '--sort', help='sort method',
                        choices=['relevance', 'update', 'submit'],
                        default='submit')
    parser.add_argument('-a', '--ascending', help='sort by ascending',
                        action='store_true')
    args = parser.parse_args()
    main(args)
