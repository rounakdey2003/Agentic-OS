"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Cpu, UserCheck } from "lucide-react";
import { api } from "@/lib/api";
import { useAuthUser } from "@/hooks/use-auth-user";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const registerSchema = z.object({
  organization_name: z.string().optional(),
  organization_slug: z.string().optional(),
  headquarters: z.string().optional(),
  currency: z.string().min(2).max(6).default("USD"),
  full_name: z.string().min(2, "Full name is required"),
  email: z.string().email("Enter a valid email"),
  department: z.string().min(2, "Department is required"),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

type RegisterForm = z.input<typeof registerSchema>;

export default function RegisterPage() {
  const { register: registerUser, loginAsGuest } = useAuthUser();
  const [error, setError] = useState<string | null>(null);
  const [orgs, setOrgs] = useState<Array<{ slug: string; name: string }>>([]);
  const [mode, setMode] = useState<"create" | "join">("create");
  const [guestLoading, setGuestLoading] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { department: "Operations", currency: "USD" },
  });

  useEffect(() => {
    api
      .getSetupStatus()
      .then((res) => {
        setOrgs(res.organizations || []);
      })
      .catch(() => {});
  }, []);

  const onSubmit = async (values: RegisterForm) => {
    setError(null);
    if (mode === "create" && !values.organization_name?.trim()) {
      setError("Organization name is required to create a new workspace.");
      return;
    }
    try {
      await registerUser({
        full_name: values.full_name,
        email: values.email,
        password: values.password,
        department: values.department,
        organization_name: mode === "create" ? values.organization_name : undefined,
        organization_slug: mode === "join" ? values.organization_slug : undefined,
        headquarters: values.headquarters,
        currency: values.currency || "USD",
      });
    } catch (err: any) {
      setError(err?.message || "Registration failed.");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 dark:bg-slate-950 p-4">
      <Card className="w-full max-w-md border-slate-200 dark:border-slate-800 shadow-sm">
        <CardHeader>
          <div className="flex items-center gap-2 text-blue-600 mb-1">
            <Cpu className="h-5 w-5" />
            <span className="text-xs font-semibold uppercase tracking-wider">Enterprise Agentic OS</span>
          </div>
          <CardTitle className="text-xl font-semibold">
            {mode === "create" ? "Create Organization & Admin Account" : "Join Existing Organization"}
          </CardTitle>
          <CardDescription>
            Start with a clean operational workspace powered by your own real data.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {orgs.length > 0 && (
            <div className="grid grid-cols-2 gap-2">
              <Button
                type="button"
                variant={mode === "create" ? "default" : "outline"}
                size="sm"
                onClick={() => setMode("create")}
                className={mode === "create" ? "bg-blue-600 text-white" : ""}
              >
                New Organization
              </Button>
              <Button
                type="button"
                variant={mode === "join" ? "default" : "outline"}
                size="sm"
                onClick={() => setMode("join")}
                className={mode === "join" ? "bg-blue-600 text-white" : ""}
              >
                Join Existing
              </Button>
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-3">
            {mode === "create" ? (
              <>
                <div>
                  <Label htmlFor="organization_name">Organization Name</Label>
                  <Input id="organization_name" placeholder="Acme Global Logistics" {...register("organization_name")} className="mt-1" />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <Label htmlFor="headquarters">Headquarters</Label>
                    <Input id="headquarters" placeholder="City, Country" {...register("headquarters")} className="mt-1" />
                  </div>
                  <div>
                    <Label htmlFor="currency">Currency</Label>
                    <Input id="currency" placeholder="USD / INR" {...register("currency")} className="mt-1" />
                  </div>
                </div>
              </>
            ) : (
              <div>
                <Label htmlFor="organization_slug">Select Organization</Label>
                <select
                  id="organization_slug"
                  {...register("organization_slug")}
                  className="mt-1 w-full rounded-md border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
                >
                  {orgs.map((o) => (
                    <option key={o.slug} value={o.slug}>
                      {o.name}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <Label htmlFor="full_name">Full Name</Label>
              <Input id="full_name" {...register("full_name")} className="mt-1" />
              {errors.full_name && <p className="mt-1 text-xs text-rose-600">{errors.full_name.message}</p>}
            </div>
            <div>
              <Label htmlFor="email">Work Email</Label>
              <Input id="email" type="email" {...register("email")} className="mt-1" />
              {errors.email && <p className="mt-1 text-xs text-rose-600">{errors.email.message}</p>}
            </div>
            <div>
              <Label htmlFor="department">Department</Label>
              <Input id="department" {...register("department")} className="mt-1" />
            </div>
            <div>
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" {...register("password")} className="mt-1" />
              {errors.password && <p className="mt-1 text-xs text-rose-600">{errors.password.message}</p>}
            </div>
            {error && (
              <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {error}
              </div>
            )}
            <Button type="submit" disabled={isSubmitting || guestLoading} className="w-full bg-blue-600 hover:bg-blue-700 text-white">
              {isSubmitting ? "Creating workspace..." : "Create Account"}
            </Button>
          </form>

          <Button
            type="button"
            variant="outline"
            disabled={guestLoading || isSubmitting}
            onClick={async () => {
              setError(null);
              setGuestLoading(true);
              try {
                await loginAsGuest();
              } catch (err: any) {
                setError(err?.message || "Guest access failed.");
              } finally {
                setGuestLoading(false);
              }
            }}
            className="w-full border-blue-200 dark:border-blue-800 hover:bg-blue-50 dark:hover:bg-blue-950/40 text-blue-700 dark:text-blue-300 font-medium"
          >
            <UserCheck className="mr-2 h-4 w-4" />
            {guestLoading ? "Entering Guest Workspace..." : "Continue as Guest (Skip Signup)"}
          </Button>
          <p className="text-center text-xs text-slate-500">
            Already registered?{" "}
            <Link href="/login" className="text-blue-600 hover:underline font-medium">
              Sign in
            </Link>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
