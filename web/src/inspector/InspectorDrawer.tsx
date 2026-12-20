import StructureCard from './StructureCard'
import { useInspector } from './InspectorContext'

export default function InspectorDrawer() {
  const { open, setOpen, payloads } = useInspector()
  return (
    <aside className={`inspector ${open ? 'open' : ''}`} aria-label="DS Inspector">
      <button className="inspector-tab" onClick={() => setOpen(!open)}>
        {open ? 'Hide ▸' : '◂ DS Inspector'}
      </button>
      {open && (
        <div className="inspector-body">
          <h2>DS Inspector</h2>
          {payloads.length === 0 ? (
            <p className="muted">Run an action to see the data structure behind it.</p>
          ) : (
            payloads.map((p, i) => <StructureCard key={`${i}-${p.structure}-${p.operation}-${p.steps.length}`} p={p} />)
          )}
        </div>
      )}
    </aside>
  )
}
