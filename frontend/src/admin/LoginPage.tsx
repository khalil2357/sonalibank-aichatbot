import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useQueryClient } from '@tanstack/react-query'
import { useLocation, useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../lib/api'

const schema = z.object({
  username: z.string().trim().min(3, 'Enter your username').max(64).regex(/^[A-Za-z0-9._-]+$/, 'Invalid characters'),
  password: z.string().min(1, 'Enter your password').max(128),
})
type Form = z.infer<typeof schema>

export default function LoginPage() {
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<Form>({ resolver: zodResolver(schema) })
  const [error, setError] = useState<string | null>(null)
  const [show, setShow] = useState(false)
  const qc = useQueryClient()
  const nav = useNavigate()
  const loc = useLocation() as { state?: { from?: string } }

  const onSubmit = async (v: Form) => {
    setError(null)
    try {
      await api.post('/auth/login', v)
      await qc.invalidateQueries({ queryKey: ['me'] })
      nav(loc.state?.from && loc.state.from.startsWith('/admin') ? loc.state.from : '/admin', { replace: true })
    } catch (e) { setError(errorMessage(e, 'Sign-in failed')) }
  }

  return (
    <div className="flex min-h-full flex-col bg-white">
      <header className="sticky top-0 z-10 border-b border-line bg-white">
        <div className="mx-auto flex h-16 max-w-[1300px] items-center justify-between px-4 sm:px-6 lg:px-8">
          <a href="/" className="flex items-center gap-2.5">
            <img src="/favicon.svg" alt="" className="h-8 w-8" />
            <span className="text-[14px] font-bold uppercase tracking-[0.06em] text-brand">Sonali Bank PLC</span>
          </a>
          <a href="/" className="text-[13px] font-semibold text-brand hover:text-brand-hover">Customer assistant →</a>
        </div>
      </header>
      <main className="grid flex-1 grid-cols-1 lg:grid-cols-12">
        <div className="relative hidden overflow-hidden bg-brand lg:col-span-6 lg:block">
          <div className="absolute inset-0 opacity-[0.07]" style={{ backgroundImage: 'radial-gradient(#fff 1px, transparent 1px)', backgroundSize: '22px 22px' }} />
          <div className="relative flex h-full flex-col justify-end p-14 text-white">
            <div className="mb-4 h-1 w-12 rounded bg-[#D4A62A]" />
            <h2 className="max-w-md text-[28px] font-bold leading-tight">Knowledge Management Console</h2>
            <p className="mt-3 max-w-md text-[14px] leading-relaxed text-white/80">
              Review, verify and publish the official information that the Sonali Bank AI Assistant uses to answer customers.
              Only approved content reaches the production index.
            </p>
            <p className="mt-10 text-[12px] text-white/60">Authorised bank personnel only. All actions are recorded in the audit log.</p>
          </div>
        </div>
        <div className="flex items-center justify-center p-6 sm:p-10 lg:col-span-6 lg:px-14 lg:py-8">
          <div className="w-full max-w-[440px]">
            <h1 className="text-[24px] font-bold text-ink">Sign In</h1>
            <p className="mt-1 text-[13px] text-body">Administrator access to the knowledge base.</p>
            <form className="mt-5 space-y-3.5" onSubmit={handleSubmit(onSubmit)} noValidate>
              <div>
                <label htmlFor="username" className="label">Username</label>
                <input id="username" autoComplete="username" className="field" {...register('username')} aria-invalid={!!errors.username} />
                {errors.username && <p className="mt-1 text-[12px] text-danger">{errors.username.message}</p>}
              </div>
              <div>
                <label htmlFor="password" className="label">Password</label>
                <div className="relative">
                  <input id="password" type={show ? 'text' : 'password'} autoComplete="current-password" className="field pr-16" {...register('password')} aria-invalid={!!errors.password} />
                  <button type="button" onClick={() => setShow(!show)} className="absolute top-1/2 right-2 -translate-y-1/2 rounded px-2 py-1 text-[12px] font-semibold text-body hover:text-brand">
                    {show ? 'Hide' : 'Show'}
                  </button>
                </div>
                {errors.password && <p className="mt-1 text-[12px] text-danger">{errors.password.message}</p>}
              </div>
              {error && <div role="alert" className="rounded-md bg-danger-soft px-3 py-2 text-[12.5px] text-danger">{error}</div>}
              <button type="submit" className="btn-primary h-11 w-full text-[14px]" disabled={isSubmitting}>
                {isSubmitting ? 'Signing in…' : 'Sign In'}
              </button>
            </form>
            <div className="mt-5 flex items-center justify-between text-[12.5px] text-body">
              <span>Trouble signing in?</span>
              <span className="font-semibold text-brand">Contact the ICT Division</span>
            </div>
          </div>
        </div>
      </main>
      <footer className="border-t border-line bg-canvas">
        <div className="mx-auto flex max-w-[1300px] flex-col justify-between gap-2 px-4 py-5 text-[12px] text-body sm:flex-row sm:px-6 lg:px-8">
          <span>© Sonali Bank PLC · Information assistant knowledge console</span>
          <span>Hotline 16639</span>
        </div>
      </footer>
    </div>)
}
