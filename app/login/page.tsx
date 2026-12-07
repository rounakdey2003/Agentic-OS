"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Cpu, Lock } from "lucide-react";
import { api } from "@/lib/api";
import { useAuthUser } from "@/hooks/use-auth-user";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

type LoginForm = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const { login } = useAuthUser();
  const [error, setError] = useState<string | null>(null);
  const [setupRequired, setSetupRequired] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  useEffect(() => {
    api
      .getSetupStatus()
      .then((res) => setSetupRequired(Boolean(res.setup_required)))
      .catch(() => {});
  }, []);

  const onSubmit = async (values: LoginForm) => {
    setError(null);
    try {
      await login(values.email, values.password);
    } catch (err: any) {
      setError(err?.message || "Authentication failed.");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 dark:bg-slate-950 p-4">
      <Card className="w-full max-w-md border-slate-200 dark:border-slate-800 shadow-sm">
        <CardHeader className="space-y-1">
          <div className="flex items-center gap-2 text-blue-600 mb-1">
            <Cpu className="h-5 w-5" />
            <span className="text-xs font-semibold uppercase tracking-wider">Enterprise Agentic OS</span>
          </div>
          <CardTitle className="text-xl font-semibold">Sign in to Operations</CardTitle>
          <CardDescription>
            One instruction. Multiple collaborating agents. One coordinated business operation.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {setupRequired && (
            <div className="rounded-md border border-blue-200 bg-blue-50 dark:bg-blue-950/40 dark:border-blue-800 p-3 text-xs text-blue-800 dark:text-blue-200">
              <p className="font-semibold">Fresh workspace detected</p>
              <p className="mt-0.5">No users exist yet. Create your organization and Admin account first.</p>
              <Link href="/register" className="mt-2 inline-block font-semibold text-blue-600 hover:underline">
                Set up Organization &rarr;
              </Link>
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-3">
            <div>
              <Label htmlFor="email">Work Email</Label>
              <Input id="email" type="email" placeholder="you@company.com" {...register("email")} className="mt-1" />
              {errors.email && <p className="mt-1 text-xs text-rose-600">{errors.email.message}</p>}
            </div>
            <div>
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" placeholder="Enter your password" {...register("password")} className="mt-1" />
              {errors.password && <p className="mt-1 text-xs text-rose-600">{errors.password.message}</p>}
            </div>
            {error && (
              <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {error}
              </div>
            )}
            <Button type="submit" disabled={isSubmitting} className="w-full bg-blue-600 hover:bg-blue-700 text-white">
              <Lock className="mr-2 h-4 w-4" />
              {isSubmitting ? "Signing in..." : "Sign In"}
            </Button>
          </form>

          <p className="text-center text-xs text-slate-500">
            New organization or operator?{" "}
            <Link href="/register" className="text-blue-600 hover:underline font-medium">
              Create workspace or register
            </Link>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
