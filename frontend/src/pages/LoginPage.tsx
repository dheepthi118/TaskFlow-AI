import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Zap } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

export default function LoginPage() {
  const { login } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();
  const [email, setEmail] = useState("demo@taskflow.ai");
  const [password, setPassword] = useState("Demo1234!");
  const [showPass, setShowPass] = useState(false);
  const [loading, setLoading] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      await login(email, password);
      navigate("/dashboard");
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-screen flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center gap-3 text-center">
          <div className="rounded-2xl bg-primary p-3 text-primary-foreground shadow-raised">
            <Zap className="h-8 w-8" />
          </div>
          <div>
            <h1 className="text-2xl font-bold">TaskFlow AI</h1>
            <p className="text-sm text-muted-foreground">
              Autonomous Personal Productivity Agent
            </p>
          </div>
        </div>

        <div className="card auth-card p-7">
          <h2 className="mb-6 text-lg font-semibold">Sign in</h2>
          <form onSubmit={submit} className="space-y-4" noValidate>
            <label className="block text-sm font-medium">
              Email
              <input
                type="email"
                className="input mt-1"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
              />
            </label>

            <label className="block text-sm font-medium">
              Password
              <div className="relative mt-1">
                <input
                  type={showPass ? "text" : "password"}
                  className="input pr-10"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  autoComplete="current-password"
                />
                <button
                  type="button"
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground"
                  onClick={() => setShowPass((s) => !s)}
                  tabIndex={-1}
                >
                  {showPass ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
            </label>

            <button
              type="submit"
              className="btn-primary w-full"
              disabled={loading}
            >
              {loading ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <div className="mt-5 rounded-lg bg-muted/60 p-3 text-xs text-muted-foreground">
            <strong>Demo credentials:</strong>
            <br />
            demo@taskflow.ai / Demo1234!
          </div>

          <p className="mt-5 text-center text-sm text-muted-foreground">
            No account?{" "}
            <Link to="/register" className="font-medium text-primary hover:underline">
              Register
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
