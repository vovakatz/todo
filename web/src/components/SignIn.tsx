export function SignIn({ appName }: { appName: string }) {
  return (
    <main className="signin">
      <svg className="signin-doodle squiggle" viewBox="0 0 120 40" fill="none" aria-hidden="true" focusable="false">
        <path d="M4 20 Q 19 2 34 20 T 64 20 T 94 20 T 116 20" stroke="#93d2ca" strokeWidth="7" strokeLinecap="round" />
      </svg>
      <svg className="signin-doodle dashes" viewBox="0 0 90 40" fill="none" aria-hidden="true" focusable="false">
        <path d="M6 8h26M46 8h14M6 22h14M34 22h26M74 22h10M6 36h26M46 36h14" stroke="#1f2a37" strokeWidth="4" strokeLinecap="round" />
      </svg>
      <div className="signin-card">
        <h1>{appName}</h1>
        <p>Sign in with your Google account to see the family board.</p>
        <a className="button primary" href="/auth/login">
          Sign in with Google
        </a>
      </div>
    </main>
  )
}
