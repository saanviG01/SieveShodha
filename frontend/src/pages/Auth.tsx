import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Mail,
  LockKeyhole,
  Eye,
  EyeOff,
  ArrowRight,
  UserRound,
  Sun,
  Moon,
} from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { api, client, Button, Icon, error, toast } from "../shared";
import { Artwork } from "../components/Artwork";
export function Brand({ sidebar = false }) {
  return (
    <div className="brand">
      <img width="38" src="/mark.svg" alt="" />
      <span>SieveShodha{sidebar && <small>AI Memory Security</small>}</span>
    </div>
  );
}
export function Field({
  label,
  type = "text",
  issue,
  icon: Glyph,
  ...props
}: any) {
  const [show, set] = useState(false);
  return (
    <div>
      <label htmlFor={props.name}>{label}</label>
      <div className="field">
        {Glyph && <Glyph />}
        <input id={props.name} type={show ? "text" : type} {...props} />
        {type === "password" && (
          <Icon
            label={show ? "Hide password" : "Show password"}
            onClick={() => set(!show)}
          >
            {show ? <EyeOff /> : <Eye />}
          </Icon>
        )}
      </div>
      {issue && <small role="alert">{issue.message}</small>}
    </div>
  );
}
export function Auth({ registering = false }) {
  const go = useNavigate();
  const [dark, set] = useState(
    document.documentElement.classList.contains("dark"),
  );
  const schema = z
    .object({
      email: z.string().trim().email("Enter a valid email address."),
      password: z
        .string()
        .min(
          registering ? 10 : 1,
          registering ? "Use at least 10 characters." : "Enter your password.",
        )
        .max(128),
      name: registering
        ? z.string().trim().min(1, "Enter your name.").max(160)
        : z.string().optional(),
      confirm: z.string().optional(),
      remember: z.boolean().optional(),
    })
    .refine((v) => !registering || v.password === v.confirm, {
      message: "Passwords must match.",
      path: ["confirm"],
    });
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    setError,
  } = useForm({ resolver: zodResolver(schema) });
  return (
    <div className="auth">
      <section className="visual">
        <Brand />
        <div className="artwrap">
          <Artwork />
          <div className="intro">
            <h1>
              AI Memory Security
              <br />
              <span>and Recovery Platform</span>
            </h1>
            <p>
              Manage your documents, organize knowledge sources,
              <br className="wide" /> and track changes in one secure workspace.
            </p>
          </div>
        </div>
        <small>© {new Date().getFullYear()} SieveShodha</small>
      </section>
      <section className="signin">
        <div className="mobilebrand">
          <Brand />
        </div>
        <div className="mode">
          <Icon
            label="Toggle theme"
            onClick={() => {
              document.documentElement.classList.toggle("dark");
              set(!dark);
              localStorage.theme = dark ? "light" : "dark";
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </Icon>
        </div>
        <form
          noValidate
          onSubmit={handleSubmit(
            async ({ name, email, password, remember }) => {
              try {
                if (registering) {
                  await api.post("/auth/register", { name, email, password });
                  toast.success("Account created. Sign in to continue.");
                  go("/login");
                } else {
                  const { data } = await api.post("/auth/login", {
                    email,
                    password,
                    remember,
                  });
                  client.clear();
                  client.setQueryData(["/auth/me"], data);
                  go("/dashboard", { replace: true });
                }
              } catch (e) {
                setError("root", { message: error(e) });
              }
            },
          )}
        >
          <div className="authTitle">
            <h1>{registering ? "Create your account" : "Welcome back"}</h1>
            <p>
              {registering
                ? "Get started with SieveShodha."
                : "Sign in to your SieveShodha account."}
            </p>
          </div>
          {registering && (
            <Field
              icon={UserRound}
              label="Full name"
              autoComplete="name"
              placeholder="Your full name"
              {...register("name")}
              issue={errors.name}
            />
          )}
          <Field
            label="Email address"
            type="email"
            icon={Mail}
            autoComplete="email"
            placeholder="you@company.com"
            {...register("email")}
            issue={errors.email}
          />
          <Field
            label="Password"
            icon={LockKeyhole}
            type="password"
            autoComplete={registering ? "new-password" : "current-password"}
            placeholder={
              registering ? "At least 10 characters" : "Enter your password"
            }
            {...register("password")}
            issue={errors.password}
          />
          {registering ? (
            <Field
              label="Confirm password"
              icon={LockKeyhole}
              type="password"
              autoComplete="new-password"
              placeholder="Repeat your password"
              {...register("confirm")}
              issue={errors.confirm}
            />
          ) : (
            <label className="check">
              <input type="checkbox" {...register("remember")} />
              Remember me
            </label>
          )}
          {errors.root && <small role="alert">{errors.root.message}</small>}
          <Button disabled={isSubmitting}>
            {isSubmitting
              ? "Please wait…"
              : registering
                ? "Create account"
                : "Sign in"}
            <ArrowRight />
          </Button>
          <p className="switch">
            {registering
              ? "Already have an account?"
              : "Don’t have an account?"}{" "}
            <Link to={registering ? "/login" : "/register"}>
              {registering ? "Sign in" : "Create account"}
            </Link>
          </p>
        </form>
      </section>
    </div>
  );
}
