export default function DemoBanner() {
  return (
    <div
      role="note"
      style={{
        width: '100%',
        background: 'var(--color-ink)',
        color: 'var(--color-ground-butter)',
        fontSize: 14,
        padding: '8px 28px',
        textAlign: 'center',
        boxSizing: 'border-box',
      }}
    >
      View-only demo of a real run on the sample company Northwind Labs. The AI pipeline (Docling +
      IBM Granite, running locally) is not hosted here, so uploads are off. Try it: settle the
      conflicts as HR, publish, then switch to New hire.{' '}
      <a
        href="https://youtu.be/wsgif9D2faI"
        target="_blank"
        rel="noreferrer"
        style={{ color: 'var(--color-ground-butter)', textDecoration: 'underline' }}
      >
        Watch the 3-minute video
      </a>{' '}
      ·{' '}
      <a
        href="https://github.com/handue/onboarding-metro"
        target="_blank"
        rel="noreferrer"
        style={{ color: 'var(--color-ground-butter)', textDecoration: 'underline' }}
      >
        Code on GitHub
      </a>
    </div>
  )
}
