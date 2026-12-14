export function Tabs<T extends string>({ value, onChange, options }: {
  value: T; onChange: (v: T) => void; options: readonly (readonly [T, string])[]
}) {
  return (
    <div role="tablist" className="mb-6 inline-flex flex-wrap border border-rule">
      {options.map(([k, label]) => (
        <button key={k} role="tab" aria-selected={value === k} onClick={() => onChange(k)}
          className={`label border-r border-rule px-4 py-2.5 last:border-r-0 ${value === k ? 'bg-panel-2 !text-accent' : 'hover:text-text'}`}>
          {label}
        </button>
      ))}
    </div>
  )
}
