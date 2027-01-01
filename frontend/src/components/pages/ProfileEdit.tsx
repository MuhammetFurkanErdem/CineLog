import { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router";
import { useAuth, normalizeAuthUser } from "../../hooks/useAuth";
import { ArrowLeft, Save, Upload, AlertCircle } from "lucide-react";
import { userService, DEFAULT_AVATAR } from "../../utils/api";
import { toast } from "sonner";

function compressImageToDataUrl(file: File, maxSize = 256): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const objectUrl = URL.createObjectURL(file);
    img.onload = () => {
      try {
        const canvas = document.createElement("canvas");
        const ratio = Math.min(maxSize / img.width, maxSize / img.height, 1);
        canvas.width = Math.round(img.width * ratio);
        canvas.height = Math.round(img.height * ratio);
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          reject(new Error("Canvas desteklenmiyor"));
          return;
        }
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        resolve(canvas.toDataURL("image/jpeg", 0.82));
      } catch (err) {
        reject(err);
      } finally {
        URL.revokeObjectURL(objectUrl);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      reject(new Error("Görsel okunamadı"));
    };
    img.src = objectUrl;
  });
}

export function ProfileEdit() {
  const navigate = useNavigate();
  const { currentUser, updateUser } = useAuth();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [formData, setFormData] = useState({
    name: currentUser?.name || currentUser?.username || "",
    username: currentUser?.username || "",
    bio: currentUser?.bio || "",
    avatar: currentUser?.avatar || "",
  });
  const [avatarChanged, setAvatarChanged] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!currentUser) {
      navigate("/login", { replace: true });
      return;
    }
    setFormData((prev) => ({
      name: prev.name || currentUser.name || currentUser.username || "",
      username: prev.username || currentUser.username || "",
      bio: prev.bio || currentUser.bio || "",
      avatar: prev.avatar || currentUser.avatar || "",
    }));
  }, [currentUser, navigate]);

  if (!currentUser) {
    return null;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setError(null);

    try {
      const payload: {
        username?: string;
        display_name?: string;
        bio?: string;
        picture?: string;
      } = {
        display_name: formData.name.trim(),
        bio: formData.bio.trim(),
      };

      if (formData.username.trim() !== currentUser.username) {
        payload.username = formData.username.trim();
      }

      if (avatarChanged && formData.avatar) {
        payload.picture = formData.avatar;
      }

      const updatedBackendUser = await userService.updateProfile(payload);
      updateUser(normalizeAuthUser(updatedBackendUser));
      toast.success("Profiliniz güncellendi");
      navigate("/profile");
    } catch (err: any) {
      const errorMessage =
        err.response?.data?.detail || "Profil güncellenirken bir hata oluştu.";
      setError(errorMessage);
      toast.error(errorMessage);
    } finally {
      setIsSaving(false);
    }
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (file.size > 5 * 1024 * 1024) {
      toast.error("Dosya boyutu 5MB'dan küçük olmalıdır.");
      return;
    }

    if (!file.type.startsWith("image/")) {
      toast.error("Lütfen geçerli bir resim dosyası seçin.");
      return;
    }

    try {
      const compressed = await compressImageToDataUrl(file, 256);
      setFormData((prev) => ({ ...prev, avatar: compressed }));
      setAvatarChanged(true);
    } catch {
      toast.error("Görsel işlenirken bir hata oluştu.");
    }
  };

  return (
    <div className="max-w-2xl mx-auto py-8 px-4">
      <div className="mb-8">
        <button
          onClick={() => navigate("/profile")}
          className="flex items-center gap-2 text-gray-400 hover:text-white transition-colors mb-4"
        >
          <ArrowLeft className="w-5 h-5" />
          Geri Dön
        </button>
        <h1 className="text-3xl font-bold text-white">Profili Düzenle</h1>
        <p className="text-gray-400 mt-2">
          Profil bilgilerinizi güncelleyin (tüm cihazlarınızda kaydedilir)
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6">
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-red-400 flex-shrink-0 mt-0.5" />
            <p className="text-red-300 text-sm">{error}</p>
          </div>
        )}

        {/* Avatar */}
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
          <label className="block text-sm font-medium text-gray-300 mb-4">
            Profil Fotoğrafı
          </label>
          <div className="flex items-center gap-6">
            <img
              src={formData.avatar || DEFAULT_AVATAR}
              alt="Avatar"
              onError={(e) => {
                (e.currentTarget as HTMLImageElement).src = DEFAULT_AVATAR;
              }}
              className="w-24 h-24 rounded-full object-cover ring-4 ring-purple-500/30"
            />
            <input
              type="file"
              ref={fileInputRef}
              onChange={handleFileChange}
              accept="image/*"
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="flex items-center gap-2 px-4 py-2 bg-purple-500/20 hover:bg-purple-500/30 text-purple-300 rounded-lg transition-all border border-purple-500/30"
            >
              <Upload className="w-4 h-4" />
              Fotoğraf Yükle
            </button>
          </div>
        </div>

        {/* Display Name */}
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
          <label className="block text-sm font-medium text-gray-300 mb-2">
            Görünen İsim
          </label>
          <input
            type="text"
            value={formData.name}
            onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            maxLength={80}
            className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
            placeholder="Adınız"
            required
          />
        </div>

        {/* Username */}
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
          <label className="block text-sm font-medium text-gray-300 mb-2">
            Kullanıcı Adı
          </label>
          <input
            type="text"
            value={formData.username}
            onChange={(e) => setFormData({ ...formData, username: e.target.value })}
            maxLength={30}
            className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
            placeholder="kullanici_adi"
            required
          />
        </div>

        {/* Bio */}
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
          <label className="block text-sm font-medium text-gray-300 mb-2">
            Biyografi
          </label>
          <textarea
            value={formData.bio}
            onChange={(e) => setFormData({ ...formData, bio: e.target.value })}
            rows={4}
            maxLength={500}
            className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors resize-none"
            placeholder="Kendinizden ve sevdiğiniz filmlerden bahsedin..."
          />
        </div>

        {/* Save Button */}
        <div className="flex gap-4">
          <button
            type="button"
            onClick={() => navigate("/profile")}
            className="flex-1 px-6 py-3 bg-slate-800/50 hover:bg-slate-700/50 text-white rounded-xl transition-all"
          >
            İptal
          </button>
          <button
            type="submit"
            disabled={isSaving}
            className="flex-1 px-6 py-3 bg-purple-500 hover:bg-purple-600 text-white rounded-xl transition-all flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Save className="w-5 h-5" />
            {isSaving ? "Kaydediliyor..." : "Kaydet"}
          </button>
        </div>
      </form>
    </div>
  );
}
