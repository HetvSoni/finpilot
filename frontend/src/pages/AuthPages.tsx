import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, BarChart3, Bot, Flag, PlayCircle, ShieldCheck } from "lucide-react";
import * as React from "react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";

import { Field } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Input, Separator } from "@/components/ui/primitives";
import { useAuth } from "@/context/AuthContext";
import { ApiError } from "@/services/api";

function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <div className="relative hidden overflow-hidden bg-navy-900 p-12 text-white lg:flex lg:flex-col">
        <div className="flex items-center gap-2.5">
          <img src="/favicon.svg" alt="" className="h-9 w-9" />
          <span className="text-lg font-semibold tracking-tight">FinPilot</span>
        </div>
        <div className="my-auto max-w-md">
          <p className="text-sm font-medium uppercase tracking-wider text-emerald-300">AI-powered personal finance</p>
          <h1 className="mt-3 text-4xl font-semibold leading-tight tracking-tight">Your entire financial life, in one place.</h1>
          <p className="mt-4 text-[15px] leading-relaxed text-slate-300">
            Manage accounts. Track spending. Control budgets. Understand debt. Build savings goals. Make better financial decisions.
          </p>
          <ul className="mt-10 space-y-4 text-sm">
            {[
              { i: BarChart3, t: "See where every dollar goes", d: "Income, spending and budgets update automatically." },
              { i: Flag, t: "Plan goals and pay down debt", d: "Snowball and avalanche plans with clear assumptions." },
              { i: Bot, t: "Ask your financial assistant", d: "Plain-language answers from your own records." },
            ].map(({ i: Icon, t, d }) => (
              <li key={t} className="flex gap-3">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-white/10">
                  <Icon className="h-[18px] w-[18px] text-emerald-300" />
                </span>
                <span>
                  <span className="block font-medium">{t}</span>
                  <span className="text-slate-400">{d}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <p className="flex items-center gap-2 text-xs text-slate-400">
          <ShieldCheck className="h-4 w-4" /> Local demo · all financial data is simulated · no real bank connections
        </p>
      </div>
      <div className="flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm animate-fade-in">{children}</div>
      </div>
    </div>
  );
}

function DemoButton() {
  const { loginDemo } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = React.useState(false);
  return (
    <Button
      type="button"
      variant="outline"
      className="w-full"
      loading={loading}
      onClick={async () => {
        setLoading(true);
        try {
          await loginDemo();
          navigate("/dashboard");
        } catch (e) {
          toast.error(e instanceof ApiError ? e.message : "Could not open the demo account.");
        } finally {
          setLoading(false);
        }
      }}
    >
      {!loading && <PlayCircle />} Explore the demo account
    </Button>
  );
}

const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/dashboard";
  const [serverError, setServerError] = React.useState<string | null>(null);
  const form = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema), defaultValues: { email: "", password: "" } });

  const onSubmit = form.handleSubmit(async (values) => {
    setServerError(null);
    try {
      await login(values.email, values.password);
      navigate(from, { replace: true });
    } catch (e) {
      setServerError(e instanceof ApiError ? e.message : "Sign-in failed.");
    }
  });

  return (
    <AuthShell>
      <h2 className="text-2xl font-semibold tracking-tight">Welcome back</h2>
      <p className="mt-1 text-sm text-muted-foreground">Sign in to your FinPilot account.</p>
      <form onSubmit={onSubmit} className="mt-8 space-y-4" noValidate>
        <Field label="Email" htmlFor="email" error={form.formState.errors.email?.message}>
          <Input id="email" type="email" autoComplete="email" aria-invalid={!!form.formState.errors.email} {...form.register("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={form.formState.errors.password?.message}>
          <Input id="password" type="password" autoComplete="current-password" aria-invalid={!!form.formState.errors.password} {...form.register("password")} />
        </Field>
        {serverError && <p className="rounded-lg bg-negative-soft px-3 py-2 text-sm text-negative" role="alert">{serverError}</p>}
        <Button type="submit" className="w-full" loading={form.formState.isSubmitting}>
          Sign in <ArrowRight />
        </Button>
      </form>
      <div className="my-6 flex items-center gap-3 text-xs text-muted-foreground">
        <Separator className="flex-1" /> or <Separator className="flex-1" />
      </div>
      <DemoButton />
      <p className="mt-3 text-center text-xs text-muted-foreground">
        Demo credentials: <span className="font-medium text-foreground">demo@example.com</span> / <span className="font-medium text-foreground">FinPilot@Demo1</span>
      </p>
      <p className="mt-8 text-center text-sm text-muted-foreground">
        New to FinPilot?{" "}
        <Link to="/register" className="font-medium text-primary hover:underline">Create an account</Link>
      </p>
    </AuthShell>
  );
}

const registerSchema = z
  .object({
    full_name: z.string().trim().min(2, "Enter your name.").max(120),
    email: z.string().trim().email("Enter a valid email address."),
    password: z
      .string()
      .min(8, "Use at least 8 characters.")
      .max(128)
      .regex(/[A-Za-z]/, "Include at least one letter.")
      .regex(/\d/, "Include at least one number."),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { message: "Passwords don't match.", path: ["confirm"] });

export function RegisterPage() {
  const { register: registerUser } = useAuth();
  const navigate = useNavigate();
  const [serverError, setServerError] = React.useState<string | null>(null);
  const form = useForm<z.infer<typeof registerSchema>>({
    resolver: zodResolver(registerSchema),
    defaultValues: { full_name: "", email: "", password: "", confirm: "" },
  });
  const e = form.formState.errors;

  const onSubmit = form.handleSubmit(async ({ full_name, email, password }) => {
    setServerError(null);
    try {
      await registerUser({ full_name, email, password });
      toast.success("Welcome to FinPilot! Start by adding an account.");
      navigate("/dashboard");
    } catch (err) {
      setServerError(err instanceof ApiError ? err.message : "Registration failed.");
    }
  });

  return (
    <AuthShell>
      <h2 className="text-2xl font-semibold tracking-tight">Create your account</h2>
      <p className="mt-1 text-sm text-muted-foreground">It's free and runs entirely on your computer.</p>
      <form onSubmit={onSubmit} className="mt-8 space-y-4" noValidate>
        <Field label="Full name" htmlFor="full_name" error={e.full_name?.message}>
          <Input id="full_name" autoComplete="name" aria-invalid={!!e.full_name} {...form.register("full_name")} />
        </Field>
        <Field label="Email" htmlFor="email" error={e.email?.message}>
          <Input id="email" type="email" autoComplete="email" aria-invalid={!!e.email} {...form.register("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={e.password?.message} hint="At least 8 characters, with a letter and a number.">
          <Input id="password" type="password" autoComplete="new-password" aria-invalid={!!e.password} {...form.register("password")} />
        </Field>
        <Field label="Confirm password" htmlFor="confirm" error={e.confirm?.message}>
          <Input id="confirm" type="password" autoComplete="new-password" aria-invalid={!!e.confirm} {...form.register("confirm")} />
        </Field>
        {serverError && <p className="rounded-lg bg-negative-soft px-3 py-2 text-sm text-negative" role="alert">{serverError}</p>}
        <Button type="submit" className="w-full" loading={form.formState.isSubmitting}>
          Create account <ArrowRight />
        </Button>
      </form>
      <div className="my-6 flex items-center gap-3 text-xs text-muted-foreground">
        <Separator className="flex-1" /> or <Separator className="flex-1" />
      </div>
      <DemoButton />
      <p className="mt-8 text-center text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link to="/login" className="font-medium text-primary hover:underline">Sign in</Link>
      </p>
    </AuthShell>
  );
}
