"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";

import { ApiError, apiClient } from "../libs/api";
import { safeRedirectPath } from "../libs/utils";
import { useAuth } from "../Pages/API/AuthProvider";
import { Alert, Button, Field, Input } from "../Components/ui";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const initialForm = {
  username: "",
  first_name: "",
  last_name: "",
  email: "",
  password: "",
  confirmPassword: "",
};

type FormState = typeof initialForm;
type FormField = keyof FormState;
type FieldErrors = Partial<Record<FormField, string>>;

const fieldOrder: FormField[] = [
  "first_name",
  "last_name",
  "username",
  "email",
  "password",
  "confirmPassword",
];

function validate(form: FormState): FieldErrors {
  const errors: FieldErrors = {};
  if (!form.first_name.trim()) {
    errors.first_name = "First name is required.";
  }
  if (!form.username.trim()) {
    errors.username = "Username is required.";
  }
  if (!form.email.trim()) {
    errors.email = "Email is required.";
  } else if (!EMAIL_PATTERN.test(form.email.trim())) {
    errors.email = "Enter a valid email address.";
  }
  if (!form.password) {
    errors.password = "Password is required.";
  } else if (form.password.length < 8) {
    errors.password = "Password must be at least 8 characters.";
  }
  if (!form.confirmPassword) {
    errors.confirmPassword = "Confirm your password.";
  } else if (form.password !== form.confirmPassword) {
    errors.confirmPassword = "Passwords do not match.";
  }
  return errors;
}

function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refreshAuth } = useAuth();
  const [form, setForm] = useState<FormState>(initialForm);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const errorRef = useRef<HTMLDivElement | null>(null);
  const inputRefs = useRef<Partial<Record<FormField, HTMLInputElement | null>>>({});

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const clientErrors = validate(form);
    if (Object.keys(clientErrors).length > 0) {
      setFieldErrors(clientErrors);
      setError(null);
      const firstInvalid = fieldOrder.find((field) => clientErrors[field]);
      if (firstInvalid) {
        requestAnimationFrame(() => inputRefs.current[firstInvalid]?.focus());
      }
      return;
    }

    setFieldErrors({});
    setSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/user/api/v1/auth/register/", {
        body: {
          username: form.username,
          first_name: form.first_name,
          last_name: form.last_name,
          email: form.email,
          password: form.password,
        },
      });
      await apiClient.post("/user/api/v1/auth/login/", { body: { email: form.email, password: form.password } });
      const signedIn = await refreshAuth();
      if (!signedIn) {
        setError("Your account was created, but it could not be loaded. Please sign in.");
        return;
      }
      router.push(safeRedirectPath(searchParams.get("next")));
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "We could not create your account.");
      requestAnimationFrame(() => errorRef.current?.focus());
    } finally {
      setSubmitting(false);
    }
  }

  function update(field: FormField, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
    setFieldErrors((current) => {
      const next = { ...current };
      delete next[field];
      if (field === "password") {
        delete next.confirmPassword;
      }
      return next;
    });
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4 py-16">
      <div className="w-full max-w-lg rounded-sheet border border-border bg-surface p-8 shadow-card">
        <p className="font-mono text-2xs uppercase tracking-stamp text-brand">
          Start your search
        </p>
        <h1 className="mt-2 font-display text-3xl font-bold text-foreground">
          Create your Nyumba account
        </h1>
        <p className="mt-2 text-muted-foreground">
          Save properties, contact providers, and request viewings.
        </p>
        <form onSubmit={submit} noValidate className="mt-8 space-y-5">
          <div className="grid gap-5 sm:grid-cols-2">
            <Field id="first_name" label="First name" error={fieldErrors.first_name}>
              {(props) => (
                <Input
                  {...props}
                  ref={(node) => {
                    inputRefs.current.first_name = node;
                  }}
                  autoComplete="given-name"
                  required
                  value={form.first_name}
                  onChange={(event) => update("first_name", event.target.value)}
                />
              )}
            </Field>
            <Field id="last_name" label="Last name" error={fieldErrors.last_name}>
              {(props) => (
                <Input
                  {...props}
                  ref={(node) => {
                    inputRefs.current.last_name = node;
                  }}
                  autoComplete="family-name"
                  value={form.last_name}
                  onChange={(event) => update("last_name", event.target.value)}
                />
              )}
            </Field>
          </div>
          <Field id="username" label="Username" error={fieldErrors.username}>
            {(props) => (
              <Input
                {...props}
                ref={(node) => {
                  inputRefs.current.username = node;
                }}
                autoComplete="username"
                required
                value={form.username}
                onChange={(event) => update("username", event.target.value)}
              />
            )}
          </Field>
          <Field id="email" label="Email" error={fieldErrors.email}>
            {(props) => (
              <Input
                {...props}
                ref={(node) => {
                  inputRefs.current.email = node;
                }}
                type="email"
                autoComplete="email"
                required
                value={form.email}
                onChange={(event) => update("email", event.target.value)}
              />
            )}
          </Field>
          <div className="grid gap-5 sm:grid-cols-2">
            <Field id="password" label="Password" error={fieldErrors.password}>
              {(props) => (
                <Input
                  {...props}
                  ref={(node) => {
                    inputRefs.current.password = node;
                  }}
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={form.password}
                  onChange={(event) => update("password", event.target.value)}
                />
              )}
            </Field>
            <Field id="confirmPassword" label="Confirm password" error={fieldErrors.confirmPassword}>
              {(props) => (
                <Input
                  {...props}
                  ref={(node) => {
                    inputRefs.current.confirmPassword = node;
                  }}
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={form.confirmPassword}
                  onChange={(event) => update("confirmPassword", event.target.value)}
                  onBlur={() => {
                    if (form.confirmPassword && form.password !== form.confirmPassword) {
                      setFieldErrors((current) => ({ ...current, confirmPassword: "Passwords do not match." }));
                    }
                  }}
                />
              )}
            </Field>
          </div>
          {error && (
            <div ref={errorRef} tabIndex={-1} className="outline-none">
              <Alert variant="destructive">{error}</Alert>
            </div>
          )}
          <Button type="submit" size="lg" className="w-full" disabled={submitting}>
            {submitting ? "Creating account…" : "Create account"}
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-muted-foreground">
          Already registered?{" "}
          <Link href="/login" className="font-semibold text-brand underline underline-offset-4 hover:text-brand-strong">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}

export default function RegisterPage() {
  return (
    <Suspense fallback={<main className="min-h-screen bg-background" />}>
      <RegisterForm />
    </Suspense>
  );
}
