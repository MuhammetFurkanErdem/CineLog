import { useState, useEffect } from "react";
import { Card, CardContent } from "../ui/card";
import { BarChart3, Users, Trophy, Eye, EyeOff, Check, X, Loader2, Mail } from "lucide-react";
import { TrendingMoviesCarousel } from "../shared/TrendingMoviesCarousel";
import { GoogleLogin } from "@react-oauth/google";
import { useNavigate } from "react-router-dom";
import api, { authService } from "../../utils/api";
import { useAuth } from "../../hooks/useAuth";

type TabType = "login" | "register";
type LegalModalType = "terms" | "privacy" | null;

export default function LoginPage() {
  const navigate = useNavigate();
  const { isAuthenticated, login } = useAuth();
  const [activeTab, setActiveTab] = useState<TabType>("login");
  const [legalModal, setLegalModal] = useState<LegalModalType>(null);

  // Redirect authenticated users straight to home
  useEffect(() => {
    if (isAuthenticated) {
      navigate("/", { replace: true });
    }
  }, [isAuthenticated, navigate]);

  // Login form state
  const [loginUsername, setLoginUsername] = useState(() => {
    return localStorage.getItem("rememberedUsername") || "";
  });
  const [loginPassword, setLoginPassword] = useState("");
  const [showLoginPassword, setShowLoginPassword] = useState(false);
  const [loginLoading, setLoginLoading] = useState(false);
  const [loginError, setLoginError] = useState("");
  const [rememberMe, setRememberMe] = useState(() => {
    return Boolean(localStorage.getItem("rememberedUsername"));
  });

  // Forgot password state
  const [isForgotModalOpen, setIsForgotModalOpen] = useState(false);
  const [forgotEmail, setForgotEmail] = useState("");
  const [forgotLoading, setForgotLoading] = useState(false);
  const [forgotMessage, setForgotMessage] = useState("");
  const [forgotError, setForgotError] = useState("");

  // Register form state
  const [registerUsername, setRegisterUsername] = useState("");
  const [registerEmail, setRegisterEmail] = useState("");
  const [registerPassword, setRegisterPassword] = useState("");
  const [registerPasswordConfirm, setRegisterPasswordConfirm] = useState("");
  const [showRegisterPassword, setShowRegisterPassword] = useState(false);
  const [registerLoading, setRegisterLoading] = useState(false);
  const [registerError, setRegisterError] = useState("");

  // Username availability check
  const [usernameAvailable, setUsernameAvailable] = useState<boolean | null>(null);
  const [usernameMessage, setUsernameMessage] = useState("");
  const [usernameChecking, setUsernameChecking] = useState(false);

  // Email availability check
  const [emailAvailable, setEmailAvailable] = useState<boolean | null>(null);
  const [emailMessage, setEmailMessage] = useState("");

  // Password strength
  const [passwordStrength, setPasswordStrength] = useState(0);
  const [passwordMessage, setPasswordMessage] = useState("");

  // Check username availability with debounce
  useEffect(() => {
    if (registerUsername.length < 3) {
      setUsernameAvailable(null);
      setUsernameMessage("");
      return;
    }

    const timer = setTimeout(async () => {
      setUsernameChecking(true);
      try {
        const response = await api.get(`/auth/check-username/${encodeURIComponent(registerUsername)}`);
        setUsernameAvailable(response.data.available);
        setUsernameMessage(response.data.message || "");
      } catch (error: any) {
        setUsernameAvailable(false);
        setUsernameMessage(error.response?.data?.message || "Kontrol edilemedi");
      } finally {
        setUsernameChecking(false);
      }
    }, 500);

    return () => clearTimeout(timer);
  }, [registerUsername]);

  // Check email availability
  useEffect(() => {
    if (!registerEmail || !registerEmail.includes("@")) {
      setEmailAvailable(null);
      setEmailMessage("");
      return;
    }

    const timer = setTimeout(async () => {
      try {
        const response = await api.get(`/auth/check-email/${encodeURIComponent(registerEmail)}`);
        setEmailAvailable(response.data.available);
        setEmailMessage(response.data.message || "");
      } catch (error: any) {
        if (error.response?.status === 400) {
          setEmailAvailable(false);
          setEmailMessage(error.response?.data?.message || "Bu email zaten kullanılıyor");
        } else {
          setEmailAvailable(true);
          setEmailMessage("");
        }
      }
    }, 500);

    return () => clearTimeout(timer);
  }, [registerEmail]);

  // Calculate password strength
  useEffect(() => {
    if (!registerPassword) {
      setPasswordStrength(0);
      setPasswordMessage("");
      return;
    }

    let strength = 0;
    const checks: string[] = [];

    if (registerPassword.length >= 8) {
      strength += 25;
      checks.push("✓ 8+ karakter");
    } else {
      checks.push("✗ 8+ karakter");
    }

    if (/[A-Z]/.test(registerPassword)) {
      strength += 25;
      checks.push("✓ Büyük harf");
    } else {
      checks.push("✗ Büyük harf");
    }

    if (/[a-z]/.test(registerPassword)) {
      strength += 25;
      checks.push("✓ Küçük harf");
    } else {
      checks.push("✗ Küçük harf");
    }

    if (/[0-9]/.test(registerPassword)) {
      strength += 25;
      checks.push("✓ Rakam");
    } else {
      checks.push("✗ Rakam");
    }

    setPasswordStrength(strength);
    setPasswordMessage(checks.join(" · "));
  }, [registerPassword]);

  const getPasswordStrengthColor = () => {
    if (passwordStrength <= 25) return "bg-red-500";
    if (passwordStrength <= 50) return "bg-orange-500";
    if (passwordStrength <= 75) return "bg-yellow-500";
    return "bg-green-500";
  };

  const getPasswordStrengthText = () => {
    if (passwordStrength <= 25) return "Zayıf";
    if (passwordStrength <= 50) return "Orta";
    if (passwordStrength <= 75) return "İyi";
    return "Güçlü";
  };

  const completeAuthSession = async (accessToken: string) => {
    localStorage.setItem("access_token", accessToken);
    const userResponse = await api.get("/auth/me");
    login(userResponse.data, accessToken);
    navigate("/", { replace: true });
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginLoading(true);
    setLoginError("");

    try {
      const response = await api.post("/auth/login", {
        username: loginUsername.trim(),
        password: loginPassword,
      });

      if (rememberMe) {
        localStorage.setItem("rememberedUsername", loginUsername.trim());
      } else {
        localStorage.removeItem("rememberedUsername");
      }

      await completeAuthSession(response.data.access_token);
    } catch (err: any) {
      setLoginError(err.response?.data?.detail || "Giriş yapılırken bir hata oluştu");
    } finally {
      setLoginLoading(false);
    }
  };

  const handleForgotPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setForgotLoading(true);
    setForgotError("");
    setForgotMessage("");
    try {
      const response = await authService.forgotPassword(forgotEmail.trim());
      setForgotMessage(response.message);
    } catch (err: any) {
      setForgotError(
        err.response?.data?.detail || "Sıfırlama bağlantısı gönderilirken bir hata oluştu."
      );
    } finally {
      setForgotLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setRegisterLoading(true);
    setRegisterError("");

    if (registerPassword !== registerPasswordConfirm) {
      setRegisterError("Şifreler eşleşmiyor");
      setRegisterLoading(false);
      return;
    }

    if (passwordStrength < 100) {
      setRegisterError("Şifre gereksinimleri karşılanmıyor");
      setRegisterLoading(false);
      return;
    }

    if (usernameAvailable !== true) {
      setRegisterError("Kullanıcı adı uygun değil");
      setRegisterLoading(false);
      return;
    }

    if (emailAvailable === false) {
      setRegisterError("Bu email adresi zaten kullanılıyor");
      setRegisterLoading(false);
      return;
    }

    try {
      const response = await api.post("/auth/register", {
        username: registerUsername,
        email: registerEmail.trim(),
        password: registerPassword,
      });

      await completeAuthSession(response.data.access_token);
    } catch (error: any) {
      const message =
        error.response?.data?.detail || error.response?.data?.message || "Kayıt başarısız oldu";
      setRegisterError(typeof message === "string" ? message : JSON.stringify(message));
    } finally {
      setRegisterLoading(false);
    }
  };

  const handleGoogleSuccess = async (credentialResponse: any) => {
    setLoginError("");
    setRegisterError("");
    try {
      const response = await api.post("/auth/google", {
        token: credentialResponse.credential,
      });
      await completeAuthSession(response.data.access_token);
    } catch (error: any) {
      const msg = error.response?.data?.detail || "Google ile giriş başarısız oldu. Lütfen tekrar deneyin.";
      if (activeTab === "register") setRegisterError(msg);
      else setLoginError(msg);
    }
  };

  const handleGoogleError = () => {
    const msg = "Google ile giriş başlatılamadı. Lütfen tekrar deneyin.";
    if (activeTab === "register") setRegisterError(msg);
    else setLoginError(msg);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-[#0a0118] via-[#1a0b2e] to-[#2d1b4e] overflow-x-hidden">
      <div className="container mx-auto px-4 py-12 space-y-12">
        {/* Hero Section */}
        <div className="max-w-5xl mx-auto text-center space-y-6">
          <h1 className="text-4xl md:text-6xl font-black leading-tight">
            <span className="bg-gradient-to-r from-purple-400 via-pink-500 to-purple-600 bg-clip-text text-transparent">
              CineLog
            </span>
          </h1>

          <p className="text-lg md:text-xl text-purple-200/80 max-w-2xl mx-auto font-light">
            Film ve dizi arşivini oluştur, puanla ve sinema zevkini karşılaştır.
          </p>
        </div>

        {/* Sliding Auth Panel Container */}
        <div className="max-w-[900px] mx-auto min-h-[660px] relative bg-[#111111] rounded-2xl shadow-2xl overflow-hidden border border-purple-500/10">
          {/* Mobile Tab Header */}
          <div className="flex md:hidden absolute top-0 w-full z-50 bg-black/80 backdrop-blur-md border-b border-white/10">
            <button
              onClick={() => setActiveTab("login")}
              className={`flex-1 py-4 text-center font-bold tracking-wide transition-all ${
                activeTab === "login"
                  ? "text-purple-400 border-b-2 border-purple-500"
                  : "text-gray-400 hover:text-gray-300"
              }`}
            >
              GİRİŞ YAP
            </button>
            <button
              onClick={() => setActiveTab("register")}
              className={`flex-1 py-4 text-center font-bold tracking-wide transition-all ${
                activeTab === "register"
                  ? "text-purple-400 border-b-2 border-purple-500"
                  : "text-gray-400 hover:text-gray-300"
              }`}
            >
              KAYIT OL
            </button>
          </div>

          {/* SIGN UP CONTAINER */}
          <div
            className={`absolute top-0 left-0 w-full md:w-1/2 h-full flex flex-col justify-center p-8 sm:p-12 pt-20 md:pt-12 transition-all duration-700 ease-in-out ${
              activeTab === "register"
                ? "translate-x-0 md:translate-x-[100%] opacity-100 z-20"
                : "translate-x-0 md:translate-x-[100%] opacity-0 z-0 pointer-events-none"
            }`}
          >
            <div className="text-center mb-6">
              <h2 className="text-3xl font-bold text-white tracking-wide">Hesap Oluştur</h2>
              <p className="text-gray-400 mt-1.5 text-sm">CineLog topluluğuna katıl.</p>
            </div>

            <form onSubmit={handleRegister} className="space-y-3.5">
              {registerError && (
                <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-red-400 text-sm text-center">
                  {registerError}
                </div>
              )}

              <div>
                <div className="relative">
                  <input
                    type="text"
                    value={registerUsername}
                    onChange={(e) =>
                      setRegisterUsername(e.target.value.toLowerCase().replace(/[^a-z0-9_]/g, ""))
                    }
                    placeholder="Kullanıcı Adı"
                    className="w-full px-4 py-3 pr-10 bg-[#1a1a1a] border border-[#333] rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
                    required
                    minLength={3}
                    maxLength={30}
                  />
                  <div className="absolute right-3 top-1/2 -translate-y-1/2">
                    {usernameChecking && <Loader2 className="w-4 h-4 text-gray-500 animate-spin" />}
                    {!usernameChecking && usernameAvailable === true && (
                      <Check className="w-4 h-4 text-green-400" />
                    )}
                    {!usernameChecking && usernameAvailable === false && (
                      <X className="w-4 h-4 text-red-500" />
                    )}
                  </div>
                </div>
                {usernameMessage && (
                  <p
                    className={`text-xs mt-1 px-1 ${
                      usernameAvailable ? "text-green-400" : "text-red-400"
                    }`}
                  >
                    {usernameMessage}
                  </p>
                )}
              </div>

              <div>
                <div className="relative">
                  <input
                    type="email"
                    value={registerEmail}
                    onChange={(e) => setRegisterEmail(e.target.value)}
                    placeholder="E-posta (@ornek.com)"
                    className="w-full px-4 py-3 pr-10 bg-[#1a1a1a] border border-[#333] rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
                    required
                  />
                  <div className="absolute right-3 top-1/2 -translate-y-1/2">
                    {emailAvailable === true && <Check className="w-4 h-4 text-green-400" />}
                    {emailAvailable === false && <X className="w-4 h-4 text-red-500" />}
                  </div>
                </div>
                {emailMessage && (
                  <p
                    className={`text-xs mt-1 px-1 ${
                      emailAvailable ? "text-green-400" : "text-red-400"
                    }`}
                  >
                    {emailMessage}
                  </p>
                )}
              </div>

              <div>
                <div className="relative">
                  <input
                    type={showRegisterPassword ? "text" : "password"}
                    value={registerPassword}
                    onChange={(e) => setRegisterPassword(e.target.value)}
                    placeholder="Şifre"
                    className="w-full px-4 py-3 pr-10 bg-[#1a1a1a] border border-[#333] rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
                    required
                    minLength={8}
                  />
                  <button
                    type="button"
                    onClick={() => setShowRegisterPassword(!showRegisterPassword)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 hover:text-gray-300"
                    aria-label="Şifreyi göster/gizle"
                  >
                    {showRegisterPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>

                {registerPassword && (
                  <div className="mt-2 space-y-1 px-1">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-gray-400">Şifre Gücü</span>
                      <span
                        className={
                          passwordStrength === 100
                            ? "text-green-400 font-medium"
                            : "text-gray-400"
                        }
                      >
                        {getPasswordStrengthText()}
                      </span>
                    </div>
                    <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div
                        className={`h-full transition-all duration-300 ${getPasswordStrengthColor()}`}
                        style={{ width: `${passwordStrength}%` }}
                      />
                    </div>
                    <p className="text-[11px] text-gray-400 leading-tight">{passwordMessage}</p>
                  </div>
                )}
              </div>

              <div className="relative">
                <input
                  type={showRegisterPassword ? "text" : "password"}
                  value={registerPasswordConfirm}
                  onChange={(e) => setRegisterPasswordConfirm(e.target.value)}
                  placeholder="Şifre Tekrar"
                  className="w-full px-4 py-3 bg-[#1a1a1a] border border-[#333] rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
                  required
                />
                {registerPasswordConfirm && registerPassword !== registerPasswordConfirm && (
                  <p className="text-xs text-red-400 mt-1 px-1">Şifreler eşleşmiyor</p>
                )}
              </div>

              <button
                type="submit"
                disabled={
                  registerLoading ||
                  usernameAvailable !== true ||
                  emailAvailable === false ||
                  passwordStrength < 100 ||
                  !registerEmail ||
                  !registerUsername ||
                  registerPassword !== registerPasswordConfirm
                }
                className="w-full md:w-3/4 mx-auto block py-3 mt-3 bg-gradient-to-r from-purple-500 to-pink-500 hover:from-purple-600 hover:to-pink-600 text-white font-bold rounded-lg transition-all shadow-[0_0_15px_rgba(168,85,247,0.3)] disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {registerLoading ? <Loader2 className="w-5 h-5 animate-spin mx-auto" /> : "KAYIT OL"}
              </button>

              <div className="relative mt-5">
                <div className="absolute inset-0 flex items-center">
                  <div className="w-full border-t border-[#333]"></div>
                </div>
                <div className="relative flex justify-center text-sm">
                  <span className="px-4 bg-[#111111] text-gray-500 text-xs tracking-wider">veya</span>
                </div>
              </div>

              <div className="flex justify-center mt-3">
                <GoogleLogin
                  onSuccess={handleGoogleSuccess}
                  onError={handleGoogleError}
                  theme="filled_black"
                  size="large"
                  text="signup_with"
                  shape="rectangular"
                />
              </div>
            </form>
          </div>

          {/* SIGN IN CONTAINER */}
          <div
            className={`absolute top-0 left-0 w-full md:w-1/2 h-full flex flex-col justify-center p-8 sm:p-14 pt-20 md:pt-14 transition-all duration-700 ease-in-out ${
              activeTab === "login"
                ? "translate-x-0 opacity-100 z-20"
                : "translate-x-0 opacity-0 z-0 pointer-events-none"
            }`}
          >
            <div className="text-center mb-10">
              <div className="flex justify-center mb-4">
                <div className="w-16 h-16 bg-gradient-to-br from-purple-500 to-pink-500 rounded-xl transform rotate-45 flex items-center justify-center shadow-[0_0_20px_rgba(168,85,247,0.4)]">
                  <span className="transform -rotate-45 text-white font-black text-xl">CL</span>
                </div>
              </div>
              <h2 className="text-3xl font-bold text-white tracking-wide">Giriş Yap</h2>
              <p className="text-gray-400 mt-2 text-sm">Devam etmek için giriş yapın.</p>
            </div>

            <form onSubmit={handleLogin} className="space-y-4">
              {loginError && (
                <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-red-400 text-sm text-center">
                  {loginError}
                </div>
              )}

              <input
                type="text"
                value={loginUsername}
                onChange={(e) => setLoginUsername(e.target.value)}
                placeholder="E-posta veya Kullanıcı Adı"
                className="w-full px-4 py-3 bg-[#1a1a1a] border border-[#333] rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
                required
              />

              <div className="relative">
                <input
                  type={showLoginPassword ? "text" : "password"}
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  placeholder="Şifre"
                  className="w-full px-4 py-3 pr-10 bg-[#1a1a1a] border border-[#333] rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowLoginPassword(!showLoginPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 hover:text-gray-300"
                  aria-label="Şifreyi göster/gizle"
                >
                  {showLoginPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>

              <div className="flex items-center justify-between mt-2 px-1 relative z-50">
                <div className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    id="rememberMe"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="w-4 h-4 rounded bg-[#1a1a1a] border-[#333] text-purple-500 focus:ring-purple-500 accent-purple-500 cursor-pointer"
                  />
                  <label
                    htmlFor="rememberMe"
                    className="text-sm text-gray-400 cursor-pointer select-none hover:text-gray-300 transition-colors"
                  >
                    Beni Hatırla
                  </label>
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    setIsForgotModalOpen(true);
                  }}
                  className="text-sm text-gray-400 hover:text-purple-400 transition-colors font-medium cursor-pointer"
                >
                  Şifremi Unuttum?
                </button>
              </div>

              <button
                type="submit"
                disabled={loginLoading}
                className="w-full md:w-1/2 mx-auto block py-3 mt-6 bg-gradient-to-r from-purple-500 to-pink-500 hover:from-purple-600 hover:to-pink-600 text-white font-bold rounded-lg transition-all shadow-[0_0_15px_rgba(168,85,247,0.3)] disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {loginLoading ? <Loader2 className="w-5 h-5 animate-spin mx-auto" /> : "GİRİŞ YAP"}
              </button>

              <div className="relative mt-6">
                <div className="absolute inset-0 flex items-center">
                  <div className="w-full border-t border-[#333]"></div>
                </div>
                <div className="relative flex justify-center text-sm">
                  <span className="px-4 bg-[#111111] text-gray-500 text-xs tracking-wider">veya</span>
                </div>
              </div>

              <div className="flex justify-center mt-4">
                <GoogleLogin
                  onSuccess={handleGoogleSuccess}
                  onError={handleGoogleError}
                  theme="filled_black"
                  size="large"
                  text="signin_with"
                  shape="rectangular"
                />
              </div>
            </form>
          </div>

          {/* OVERLAY SLIDING PANEL */}
          <div
            className={`hidden md:block absolute top-0 left-1/2 w-1/2 h-full overflow-hidden transition-transform duration-700 ease-in-out z-50 ${
              activeTab === "register" ? "-translate-x-full" : "translate-x-0"
            }`}
          >
            <div
              className={`relative -left-full w-[200%] h-full bg-gradient-to-br from-purple-600 to-pink-500 text-white transition-transform duration-700 ease-in-out ${
                activeTab === "register" ? "translate-x-1/2" : "translate-x-0"
              }`}
            >
              <div
                className={`absolute top-0 left-0 flex flex-col items-center justify-center w-1/2 h-full p-12 text-center transition-transform duration-700 ease-in-out ${
                  activeTab === "register" ? "translate-x-0" : "-translate-x-[20%]"
                }`}
              >
                <h2 className="text-4xl font-black mb-4 tracking-wider">Tekrar Hoş Geldin!</h2>
                <p className="mb-8 font-medium text-white/90">
                  Zaten bir hesabın var mı? Kendi bilgilerinle giriş yap.
                </p>
                <button
                  onClick={() => setActiveTab("login")}
                  className="px-12 py-3 border-2 border-white rounded-full font-bold tracking-wider hover:bg-white hover:text-purple-600 transition-colors shadow-lg"
                >
                  GİRİŞ YAP
                </button>
              </div>

              <div
                className={`absolute top-0 right-0 flex flex-col items-center justify-center w-1/2 h-full p-12 text-center transition-transform duration-700 ease-in-out ${
                  activeTab === "register" ? "translate-x-[20%]" : "translate-x-0"
                }`}
              >
                <h2 className="text-4xl font-black mb-4 tracking-wider">Merhaba, Sinemasever!</h2>
                <p className="mb-8 font-medium text-white/90">
                  Henüz bir hesabın yok mu? Hemen katıl ve keşfetmeye başla.
                </p>
                <button
                  onClick={() => setActiveTab("register")}
                  className="px-12 py-3 border-2 border-white rounded-full font-bold tracking-wider hover:bg-white hover:text-purple-600 transition-colors shadow-lg"
                >
                  KAYIT OL
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Trending Movies Carousel */}
        <div className="max-w-7xl mx-auto">
          <TrendingMoviesCarousel />
        </div>

        {/* Features Grid */}
        <div className="max-w-6xl mx-auto grid grid-cols-1 md:grid-cols-3 gap-8">
          <Card className="bg-white/5 backdrop-blur-xl border-purple-500/20 hover:bg-white/10 hover:border-purple-400/40 transition-all duration-500 group">
            <CardContent className="p-8 text-center space-y-5">
              <div className="w-20 h-20 mx-auto bg-gradient-to-br from-teal-400 to-cyan-500 rounded-3xl flex items-center justify-center shadow-lg shadow-teal-500/30 group-hover:shadow-teal-500/60 transition-shadow duration-500">
                <BarChart3 className="h-10 w-10 text-white" />
              </div>
              <h3 className="text-2xl font-bold text-teal-400">Detaylı İstatistikler</h3>
              <p className="text-purple-200/60 text-base leading-relaxed">
                İzlediğin film, dizi ve animelerin detaylı analizini gör, izleme alışkanlıklarını keşfet.
              </p>
            </CardContent>
          </Card>

          <Card className="bg-white/5 backdrop-blur-xl border-purple-500/20 hover:bg-white/10 hover:border-purple-400/40 transition-all duration-500 group">
            <CardContent className="p-8 text-center space-y-5">
              <div className="w-20 h-20 mx-auto bg-gradient-to-br from-yellow-400 to-orange-500 rounded-3xl flex items-center justify-center shadow-lg shadow-yellow-500/30 group-hover:shadow-yellow-500/60 transition-shadow duration-500">
                <Users className="h-10 w-10 text-white" />
              </div>
              <h3 className="text-2xl font-bold text-yellow-400">Sosyal Uyum Skoru</h3>
              <p className="text-purple-200/60 text-base leading-relaxed">
                Arkadaşlarınla sinema zevkini karşılaştır, uyum skorunu hesapla.
              </p>
            </CardContent>
          </Card>

          <Card className="bg-white/5 backdrop-blur-xl border-purple-500/20 hover:bg-white/10 hover:border-purple-400/40 transition-all duration-500 group">
            <CardContent className="p-8 text-center space-y-5">
              <div className="w-20 h-20 mx-auto bg-gradient-to-br from-pink-400 to-purple-500 rounded-3xl flex items-center justify-center shadow-lg shadow-pink-500/30 group-hover:shadow-pink-500/60 transition-shadow duration-500">
                <Trophy className="h-10 w-10 text-white" />
              </div>
              <h3 className="text-2xl font-bold text-pink-400">Rozet ve Ödüller</h3>
              <p className="text-purple-200/60 text-base leading-relaxed">
                İzleme hedeflerini tamamla, özel rozetler kazan ve koleksiyonunu genişlet.
              </p>
            </CardContent>
          </Card>
        </div>

        {/* Footer */}
        <div className="max-w-4xl mx-auto text-center pt-8">
          <p className="text-purple-300/40 text-sm">
            Giriş yaparak{" "}
            <button
              type="button"
              onClick={() => setLegalModal("terms")}
              className="text-purple-400/80 hover:text-purple-300 underline transition-colors"
            >
              Kullanım Koşulları
            </button>
            &apos;nı ve{" "}
            <button
              type="button"
              onClick={() => setLegalModal("privacy")}
              className="text-purple-400/80 hover:text-purple-300 underline transition-colors"
            >
              Gizlilik Politikası
            </button>
            &apos;nı kabul etmiş olursunuz.
          </p>
        </div>
      </div>

      {/* Forgot Password Modal */}
      {isForgotModalOpen && (
        <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
          <div className="bg-[#111111] border border-purple-500/20 rounded-2xl p-8 max-w-md w-full shadow-2xl relative">
            <button
              onClick={() => setIsForgotModalOpen(false)}
              className="absolute top-4 right-4 text-gray-500 hover:text-white transition-colors"
            >
              <X className="w-6 h-6" />
            </button>

            <h3 className="text-2xl font-bold text-white mb-2">Şifremi Unuttum</h3>
            <p className="text-gray-400 text-sm mb-6">
              Kayıtlı e-posta adresinizi girin. Size şifrenizi sıfırlamanız için bir bağlantı göndereceğiz.
            </p>

            <form onSubmit={handleForgotPassword} className="space-y-4">
              {forgotMessage && (
                <div className="p-3 bg-green-500/10 border border-green-500/20 rounded-lg text-green-400 text-sm text-center">
                  {forgotMessage}
                </div>
              )}
              {forgotError && (
                <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-red-400 text-sm text-center">
                  {forgotError}
                </div>
              )}

              <div className="relative">
                <Mail className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-500" />
                <input
                  type="email"
                  value={forgotEmail}
                  onChange={(e) => setForgotEmail(e.target.value)}
                  placeholder="E-posta adresiniz"
                  className="w-full pl-10 pr-4 py-3 bg-[#1a1a1a] border border-[#333] rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
                  required
                />
              </div>

              <button
                type="submit"
                disabled={forgotLoading || !forgotEmail}
                className="w-full py-3 bg-gradient-to-r from-purple-500 to-pink-500 hover:from-purple-600 hover:to-pink-600 text-white font-bold rounded-lg transition-all shadow-lg hover:shadow-[0_0_15px_rgba(168,85,247,0.4)] disabled:opacity-50 disabled:cursor-not-allowed flex justify-center items-center"
              >
                {forgotLoading ? <Loader2 className="w-5 h-5 animate-spin" /> : "SIFIRLAMA LİNKİ GÖNDER"}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Legal Info Modal */}
      {legalModal && (
        <div
          className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/80 backdrop-blur-sm p-4"
          onClick={() => setLegalModal(null)}
        >
          <div
            className="bg-[#111111] border border-purple-500/20 rounded-2xl p-6 sm:p-8 max-w-lg w-full shadow-2xl relative space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              onClick={() => setLegalModal(null)}
              className="absolute top-4 right-4 text-gray-500 hover:text-white transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
            <h3 className="text-xl font-bold text-white">
              {legalModal === "terms" ? "Kullanım Koşulları" : "Gizlilik Politikası"}
            </h3>
            <p className="text-sm text-gray-300 leading-relaxed">
              {legalModal === "terms"
                ? "CineLog, izlediğiniz film, dizi ve animeleri takip etmeniz, puanlamanız ve arkadaşlarınızla paylaşmanız için geliştirilmiş bir sosyal takip platformudur. Platform üzerinde paylaştığınız inceleme ve yorumların topluluk kurallarına uygun olması beklenir."
                : "CineLog yalnızca hesabınızı oluşturmak için gerekli olan kullanıcı adı, e-posta ve profil bilgilerini saklar. E-posta adresiniz diğer kullanıcılara gösterilmez; izleme listeniz yalnızca size özeldir ve şifreleriniz bcrypt ile güvenli şekilde şifrelenir."}
            </p>
            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setLegalModal(null)}
                className="px-5 py-2 bg-purple-500 hover:bg-purple-600 text-white rounded-lg text-sm font-medium transition-colors"
              >
                Anladım
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
