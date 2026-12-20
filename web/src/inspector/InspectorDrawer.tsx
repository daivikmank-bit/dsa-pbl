import { useInspector } from './InspectorContext'

// Week 4 adds the renderers (ArrayView, StackView, HeapView, TreeView, ...)
// and Step / Play / Reset over `steps`. For now it shows the raw payload.
export default function InspectorDrawer() {
  const { open, setOpen, payloads } = useInspector()
  return (
    <aside className={`inspector ${open ? 'open' : ''}`} aria-label="DS Inspector">
      <button className="inspector-tab" onClick={() => setOpen(!open)}>
        {open ? 'Hide' : 'DS Inspector'}
      </button>
      {open && (
        <div className="inspector-body">
          <h2>DS Inspector</h2>
          {payloads.length === 0 ? (
            <p className="muted">Run an action to see the data structure behind it.</p>
          ) : (
            payloads.map((p, i) => (
              <section key={i} className="inspector-card">
                <h3>{p.structure}</h3>
                {p.operation && (
                  <p className="muted">
                    {p.operation} {p.complexity && `· ${p.complexity}`}
                  </p>
                )}
                <p className="muted">{p.steps.length} steps</p>
                <pre>{JSON.stringify(p.snapshot, null, 2)}</pre>
              </section>
            ))
          )}
        </div>
      )}
    </aside>
  )
}
