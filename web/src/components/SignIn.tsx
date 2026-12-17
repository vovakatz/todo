export function SignIn({ appName }: { appName: string }) {
  return (
    <main className="signin">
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
