/** The numbers behind a chart, folded away by default. Charts are never the only way to read the data. */
export function DataTable({ labels, series }: { labels: string[]; series: Array<{ name: string; values: number[] }> }) {
  return (
    <details className="data-table">
      <summary>View as table</summary>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Period</th>
              {series.map((s) => (
                <th key={s.name} scope="col">
                  {s.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {labels.map((label, i) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                {series.map((s) => (
                  <td key={s.name}>{s.values[i]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}
