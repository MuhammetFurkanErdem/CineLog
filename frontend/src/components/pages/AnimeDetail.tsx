import { useState, useEffect, useCallback } from "react";
import { useParams, Link } from "react-router";
import {
  Star,
  Heart,
  Bookmark,
  Share2,
  ThumbsUp,
  Loader2,
  Trophy,
  TrendingUp,
  Book,
  Play,
  Music,
  ChevronDown,
  ChevronUp,
  X,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { tr } from "date-fns/locale";
import { toast } from "sonner";
import {
  externalService,
  movieService,
  socialService,
  parseUtcDate,
  PLACEHOLDER_POSTER,
} from "../../utils/api";

interface AnimeData {
  mal_id: number;
  title: string;
  title_english?: string | null;
  title_japanese?: string | null;
  type?: string;
  episodes?: number | null;
  status?: string;
  aired?: {
    from: string;
    to: string;
    string: string;
  };
  duration?: string;
  rating?: string;
  score?: number | null;
  scored_by?: number;
  rank?: number | null;
  popularity?: number | null;
  synopsis?: string;
  background?: string | null;
  season?: string | null;
  year?: number | null;
  source?: string;
  studios?: Array<{ mal_id?: number; name: string }>;
  genres?: Array<{ mal_id?: number; name: string }>;
  images?: {
    jpg?: { image_url: string; large_image_url: string };
    webp?: { image_url: string; large_image_url: string };
  };
  trailer?: {
    youtube_id: string;
    url: string;
    embed_url: string;
  } | null;
  theme?: {
    openings: string[];
    endings: string[];
  };
}

interface Character {
  character: {
    mal_id?: number;
    name: string;
    images?: { jpg?: { image_url?: string } };
  };
  role: string;
  voice_actors?: Array<{
    person: { mal_id?: number; name: string; images?: { jpg?: { image_url?: string } } };
    language: string;
  }>;
}

interface UserFilm {
  id: number;
  tmdb_id: number;
  media_type?: string;
  title: string;
  poster_path: string | null;
  kisisel_puan: number | null;
  kisisel_yorum: string | null;
  izlendi: boolean;
  is_favorite: boolean;
  is_watchlist: boolean;
}

interface MediaReview {
  id: number;
  user_id: number;
  tmdb_id: number;
  title: string;
  kisisel_puan: number | null;
  kisisel_yorum: string;
  izlenme_tarihi: string;
  user: {
    id: number;
    username: string;
    display_name?: string | null;
    picture: string | null;
  };
}

function isEmptyFilmRecord(film: UserFilm): boolean {
  return (
    !film.izlendi &&
    !film.is_favorite &&
    !film.is_watchlist &&
    !film.kisisel_puan &&
    !(film.kisisel_yorum && film.kisisel_yorum.trim().length > 0)
  );
}

function parseDurationMinutes(duration?: string): number {
  if (!duration) return 24;
  const match = duration.match(/(\d+)/);
  return match ? parseInt(match[1], 10) : 24;
}

export function AnimeDetail() {
  const { animeId } = useParams();
  const [anime, setAnime] = useState<AnimeData | null>(null);
  const [characters, setCharacters] = useState<Character[]>([]);
  const [userFilm, setUserFilm] = useState<UserFilm | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  const [showThemes, setShowThemes] = useState(false);
  const [isWatched, setIsWatched] = useState(false);
  const [isFavorite, setIsFavorite] = useState(false);
  const [isWatchlist, setIsWatchlist] = useState(false);
  const [userRating, setUserRating] = useState(0);
  const [hoveredRating, setHoveredRating] = useState(0);
  const [reviewText, setReviewText] = useState("");
  const [showReviewForm, setShowReviewForm] = useState(false);

  const [reviews, setReviews] = useState<MediaReview[]>([]);
  const [reviewsLoading, setReviewsLoading] = useState(false);
  const [reviewLikes, setReviewLikes] = useState<Record<number, { count: number; liked: boolean }>>({});

  const syncFromUserFilm = useCallback((film: UserFilm | null) => {
    setUserFilm(film);
    setIsWatched(Boolean(film?.izlendi));
    setIsFavorite(Boolean(film?.is_favorite));
    setIsWatchlist(Boolean(film?.is_watchlist));
    setUserRating(film?.kisisel_puan || 0);
    setReviewText(film?.kisisel_yorum || "");
  }, []);

  const refreshReviews = useCallback(async (malId: number) => {
    setReviewsLoading(true);
    try {
      const list: MediaReview[] = await movieService.getMovieReviews(malId, "anime");
      setReviews(list);
      if (list.length > 0) {
        const interactions = await Promise.all(
          list.map((r) =>
            socialService
              .getActivityInteractions(r.id)
              .then((d) => ({ id: r.id, count: d?.like_count || 0, liked: Boolean(d?.is_liked_by_me) }))
              .catch(() => ({ id: r.id, count: 0, liked: false }))
          )
        );
        const map: Record<number, { count: number; liked: boolean }> = {};
        for (const item of interactions) map[item.id] = { count: item.count, liked: item.liked };
        setReviewLikes(map);
      } else {
        setReviewLikes({});
      }
    } catch {
      setReviews([]);
      setReviewLikes({});
    } finally {
      setReviewsLoading(false);
    }
  }, []);

  useEffect(() => {
    const fetchAnimeData = async () => {
      if (!animeId) return;
      const numericId = parseInt(animeId.replace(/^anime-/, ""), 10);
      if (Number.isNaN(numericId)) {
        setError("Geçersiz anime kimliği");
        setLoading(false);
        return;
      }

      setLoading(true);
      setError(null);
      setShowReviewForm(false);

      try {
        const [fullData, userList] = await Promise.all([
          externalService.getAnimeFullDetails(numericId),
          movieService.getUserMovies("anime").catch(() => []),
        ]);

        const info: AnimeData = fullData.info || fullData;
        setAnime(info);
        setCharacters(fullData.characters?.slice(0, 12) || []);

        const existing = (userList || []).find(
          (f: UserFilm) => f.tmdb_id === (info.mal_id || numericId) && f.media_type === "anime"
        );
        syncFromUserFilm(existing || null);
        refreshReviews(info.mal_id || numericId);
      } catch (err: any) {
        console.error("Error fetching anime:", err);
        setError(err.response?.data?.detail || "Anime bilgileri yüklenemedi");
      } finally {
        setLoading(false);
      }
    };

    fetchAnimeData();
  }, [animeId, syncFromUserFilm, refreshReviews]);

  const buildBasePayload = () => {
    if (!anime) return {};
    const posterUrl =
      anime.images?.jpg?.large_image_url || anime.images?.jpg?.image_url || null;
    return {
      tmdb_id: anime.mal_id,
      media_type: "anime",
      title: anime.title,
      poster_path: posterUrl,
      release_date: anime.year ? String(anime.year) : anime.aired?.string || null,
      overview: anime.synopsis || null,
      genres: anime.genres?.map((g) => g.name) || [],
      runtime_minutes: parseDurationMinutes(anime.duration),
    };
  };

  const cleanupIfOrphan = async (updated: UserFilm) => {
    if (isEmptyFilmRecord(updated)) {
      await movieService.deleteMovie(updated.id);
      syncFromUserFilm(null);
      return true;
    }
    syncFromUserFilm(updated);
    return false;
  };

  const handleWatchedClick = async () => {
    if (!anime || actionLoading) return;
    const nextState = !isWatched;
    setActionLoading(true);
    try {
      if (userFilm) {
        const updated = await movieService.updateMovie(userFilm.id, { izlendi: nextState });
        await cleanupIfOrphan(updated);
      } else if (nextState) {
        const created = await movieService.addMovie({ ...buildBasePayload(), izlendi: true });
        syncFromUserFilm(created);
      }
      toast.success(nextState ? "Anime izlendi olarak işaretlendi" : "İzlendi işareti kaldırıldı");
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "İzleme durumu güncellenemedi");
    } finally {
      setActionLoading(false);
    }
  };

  const handleFavoriteClick = async () => {
    if (!anime || actionLoading) return;
    const nextState = !isFavorite;
    setActionLoading(true);
    try {
      if (userFilm) {
        const updated = await movieService.updateMovie(userFilm.id, { is_favorite: nextState });
        await cleanupIfOrphan(updated);
      } else if (nextState) {
        const created = await movieService.addMovie({ ...buildBasePayload(), is_favorite: true });
        syncFromUserFilm(created);
      }
      toast.success(nextState ? "Favorilere eklendi" : "Favorilerden çıkarıldı");
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "Favori durumu güncellenemedi");
    } finally {
      setActionLoading(false);
    }
  };

  const handleWatchlistClick = async () => {
    if (!anime || actionLoading) return;
    const nextState = !isWatchlist;
    setActionLoading(true);
    try {
      if (userFilm) {
        const updated = await movieService.updateMovie(userFilm.id, { is_watchlist: nextState });
        await cleanupIfOrphan(updated);
      } else if (nextState) {
        const created = await movieService.addMovie({ ...buildBasePayload(), is_watchlist: true });
        syncFromUserFilm(created);
      }
      toast.success(nextState ? "İzleme listesine eklendi" : "İzleme listesinden çıkarıldı");
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "İzleme listesi güncellenemedi");
    } finally {
      setActionLoading(false);
    }
  };

  const handleRatingClick = async (rating: number) => {
    if (!anime || actionLoading) return;
    setActionLoading(true);
    try {
      if (userFilm) {
        const updated = await movieService.updateMovie(userFilm.id, {
          kisisel_puan: rating,
          izlendi: true,
        });
        syncFromUserFilm(updated);
      } else {
        const created = await movieService.addMovie({
          ...buildBasePayload(),
          izlendi: true,
          kisisel_puan: rating,
        });
        syncFromUserFilm(created);
      }
      toast.success(`${rating}/10 puan kaydedildi`);
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "Puan verilemedi");
    } finally {
      setActionLoading(false);
    }
  };

  const handleClearRating = async () => {
    if (!anime || !userFilm || actionLoading) return;
    setActionLoading(true);
    try {
      const updated = await movieService.updateMovie(userFilm.id, { kisisel_puan: null });
      await cleanupIfOrphan(updated);
      toast.success("Puan kaldırıldı");
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "Puan kaldırılamadı");
    } finally {
      setActionLoading(false);
    }
  };

  const handleReviewSubmit = async () => {
    if (!anime || actionLoading || !reviewText.trim()) return;
    setActionLoading(true);
    try {
      if (userFilm) {
        const updated = await movieService.updateMovie(userFilm.id, {
          kisisel_yorum: reviewText.trim(),
          izlendi: true,
        });
        syncFromUserFilm(updated);
      } else {
        const created = await movieService.addMovie({
          ...buildBasePayload(),
          izlendi: true,
          kisisel_yorum: reviewText.trim(),
        });
        syncFromUserFilm(created);
      }
      setShowReviewForm(false);
      toast.success("İncelemeniz kaydedildi");
      await refreshReviews(anime.mal_id);
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "İnceleme paylaşılamadı");
    } finally {
      setActionLoading(false);
    }
  };

  const handleReviewDelete = async () => {
    if (!anime || !userFilm || actionLoading) return;
    setActionLoading(true);
    try {
      const updated = await movieService.updateMovie(userFilm.id, { kisisel_yorum: null });
      await cleanupIfOrphan(updated);
      setShowReviewForm(false);
      toast.success("İnceleme kaldırıldı");
      await refreshReviews(anime.mal_id);
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "İnceleme silinemedi");
    } finally {
      setActionLoading(false);
    }
  };

  const handleToggleReviewLike = async (reviewId: number) => {
    const current = reviewLikes[reviewId] || { count: 0, liked: false };
    const nextLiked = !current.liked;
    setReviewLikes((prev) => ({
      ...prev,
      [reviewId]: { liked: nextLiked, count: Math.max(0, current.count + (nextLiked ? 1 : -1)) },
    }));
    try {
      if (nextLiked) await socialService.likeActivity(reviewId);
      else await socialService.unlikeActivity(reviewId);
    } catch {
      setReviewLikes((prev) => ({ ...prev, [reviewId]: current }));
      toast.error("Beğeni işlemi tamamlanamadı");
    }
  };

  const handleShare = async () => {
    if (!anime) return;
    if (navigator.share) {
      try {
        await navigator.share({
          title: anime.title,
          text: `${anime.title} animesini CineLog'da keşfet!`,
          url: window.location.href,
        });
        return;
      } catch {
        // Fallback to clipboard
      }
    }
    try {
      await navigator.clipboard.writeText(window.location.href);
      toast.success("Bağlantı panoya kopyalandı");
    } catch {
      toast.error("Bağlantı kopyalanamadı");
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <Loader2 className="w-8 h-8 text-purple-500 animate-spin" />
        <span className="ml-2 text-gray-400">Anime yükleniyor...</span>
      </div>
    );
  }

  if (error || !anime) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-400">{error || "Anime bulunamadı"}</p>
        <Link
          to="/discover"
          className="mt-4 inline-block px-6 py-3 bg-purple-500 hover:bg-purple-600 text-white rounded-xl transition-all"
        >
          Keşfet Sayfasına Dön
        </Link>
      </div>
    );
  }

  const posterUrl =
    anime.images?.jpg?.large_image_url || anime.images?.jpg?.image_url || PLACEHOLDER_POSTER;

  return (
    <div className="space-y-8 overflow-x-hidden">
      {/* Hero Section */}
      <div className="relative">
        <div className="flex flex-col md:flex-row gap-4 sm:gap-8">
          {/* Poster */}
          <div className="flex-shrink-0 w-full md:w-[300px] space-y-4">
            <img
              src={posterUrl}
              alt={anime.title}
              onError={(e) => {
                (e.currentTarget as HTMLImageElement).src = PLACEHOLDER_POSTER;
              }}
              className="w-full max-w-[250px] mx-auto md:max-w-none rounded-xl object-cover shadow-2xl"
            />

            <div className="grid grid-cols-2 gap-3">
              <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-3 text-center">
                <Trophy className="w-5 h-5 text-yellow-400 mx-auto mb-1" />
                <div className="text-xs text-gray-400">Sıralama</div>
                <div className="text-lg font-bold text-yellow-400">
                  {anime.rank ? `#${anime.rank}` : "—"}
                </div>
              </div>
              <div className="bg-blue-500/10 border border-blue-500/30 rounded-lg p-3 text-center">
                <TrendingUp className="w-5 h-5 text-blue-400 mx-auto mb-1" />
                <div className="text-xs text-gray-400">Popülerlik</div>
                <div className="text-lg font-bold text-blue-400">
                  {anime.popularity ? `#${anime.popularity}` : "—"}
                </div>
              </div>
            </div>
          </div>

          {/* Content */}
          <div className="flex-1 min-w-0 flex flex-col space-y-5">
            <div>
              <h1 className="text-3xl md:text-4xl font-bold text-white leading-tight mb-2 break-words">
                {anime.title}
              </h1>
              {anime.title_english && anime.title_english !== anime.title && (
                <h2 className="text-xl text-gray-400 mb-2 break-words">{anime.title_english}</h2>
              )}
              {anime.title_japanese && (
                <h3 className="text-lg text-gray-500 break-words">{anime.title_japanese}</h3>
              )}

              <div className="flex items-center gap-3 text-sm text-gray-400 flex-wrap mt-3">
                {anime.type && (
                  <>
                    <span className="px-2 py-1 bg-purple-500/20 text-purple-300 rounded">
                      {anime.type}
                    </span>
                    <span>•</span>
                  </>
                )}
                {anime.episodes && (
                  <>
                    <span>{anime.episodes} Bölüm</span>
                    <span>•</span>
                  </>
                )}
                {anime.year && (
                  <>
                    <span>{anime.year}</span>
                    <span>•</span>
                  </>
                )}
                {anime.score && (
                  <div className="flex items-center gap-1.5">
                    <Star className="w-4 h-4 text-yellow-400 fill-yellow-400" />
                    <span className="text-yellow-400 font-medium">
                      {anime.score.toFixed(2)}
                    </span>
                    {anime.scored_by ? (
                      <span className="text-gray-500">({anime.scored_by.toLocaleString()} oy)</span>
                    ) : null}
                  </div>
                )}
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              {anime.status && (
                <span className="text-xs px-3 py-1.5 rounded-md bg-blue-500/20 text-blue-300 border border-blue-500/30">
                  📺 {anime.status}
                </span>
              )}
              {anime.source && (
                <span className="text-xs px-3 py-1.5 rounded-md bg-green-500/20 text-green-300 border border-green-500/30 flex items-center gap-1">
                  <Book className="w-3 h-3" />
                  {anime.source}
                </span>
              )}
              {anime.rating && (
                <span className="text-xs px-3 py-1.5 rounded-md bg-orange-500/20 text-orange-300 border border-orange-500/30">
                  {anime.rating}
                </span>
              )}
              {anime.duration && (
                <span className="text-xs px-3 py-1.5 rounded-md bg-slate-500/20 text-slate-300 border border-slate-500/30">
                  ⏱️ {anime.duration}
                </span>
              )}
            </div>

            {anime.genres && anime.genres.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {anime.genres.map((genre, idx) => (
                  <span
                    key={genre.mal_id || idx}
                    className="text-sm px-3 py-1 rounded-md bg-slate-800/50 text-gray-300 border border-slate-700/50"
                  >
                    {genre.name}
                  </span>
                ))}
              </div>
            )}

            <div className="flex flex-wrap gap-3">
              <button
                onClick={handleWatchedClick}
                disabled={actionLoading}
                className={`px-6 py-2.5 rounded-lg font-medium transition-all shadow-md hover:shadow-lg disabled:opacity-50 disabled:cursor-not-allowed ${
                  isWatched
                    ? "bg-green-500 text-white"
                    : "bg-gradient-to-r from-purple-500 to-pink-500 text-white hover:from-purple-600 hover:to-pink-600"
                }`}
              >
                {actionLoading ? (
                  <Loader2 className="w-5 h-5 animate-spin" />
                ) : isWatched ? (
                  "✓ İzlendi"
                ) : (
                  "İzledim"
                )}
              </button>

              <button
                onClick={handleFavoriteClick}
                disabled={actionLoading}
                title="Favorilere Ekle"
                className={`p-2.5 rounded-lg transition-all border disabled:opacity-50 disabled:cursor-not-allowed ${
                  isFavorite
                    ? "bg-pink-500/20 border-pink-500/50 text-pink-400"
                    : "bg-slate-800/30 border-slate-700 text-gray-400 hover:border-pink-400/50 hover:text-pink-400"
                }`}
              >
                <Heart className={`w-5 h-5 ${isFavorite ? "fill-current" : ""}`} />
              </button>

              <button
                onClick={handleWatchlistClick}
                disabled={actionLoading}
                title="İzleme Listesine Ekle"
                className={`p-2.5 rounded-lg transition-all border disabled:opacity-50 disabled:cursor-not-allowed ${
                  isWatchlist
                    ? "bg-blue-500/20 border-blue-500/50 text-blue-400"
                    : "bg-slate-800/30 border-slate-700 text-gray-400 hover:border-blue-400/50 hover:text-blue-400"
                }`}
              >
                <Bookmark className={`w-5 h-5 ${isWatchlist ? "fill-current" : ""}`} />
              </button>

              <button
                onClick={handleShare}
                title="Paylaş"
                className="p-2.5 rounded-lg bg-slate-800/30 border border-slate-700 text-gray-400 hover:border-slate-600 hover:text-white transition-all"
              >
                <Share2 className="w-5 h-5" />
              </button>
            </div>

            {anime.synopsis && (
              <div className="space-y-2">
                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">
                  ÖZET
                </h3>
                <p className="text-base text-gray-300 leading-relaxed break-words">
                  {anime.synopsis}
                </p>
              </div>
            )}

            {anime.background && (
              <div className="space-y-2">
                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">
                  ARKA PLAN
                </h3>
                <p className="text-sm text-gray-400 leading-relaxed break-words">
                  {anime.background}
                </p>
              </div>
            )}

            {anime.studios && anime.studios.length > 0 && (
              <div className="flex items-center gap-2 text-sm">
                <span className="text-gray-500">Stüdyo:</span>
                <span className="text-white font-medium">
                  {anime.studios.map((s) => s.name).join(", ")}
                </span>
              </div>
            )}

            {anime.aired?.string && (
              <div className="flex items-center gap-2 text-sm">
                <span className="text-gray-500">Yayın:</span>
                <span className="text-white font-medium">{anime.aired.string}</span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Trailer */}
      {anime.trailer?.embed_url && (
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
          <h2 className="text-2xl text-white mb-4 flex items-center gap-2">
            <Play className="w-6 h-6 text-purple-400" />
            Fragman
          </h2>
          <div className="aspect-video rounded-lg overflow-hidden">
            <iframe
              src={anime.trailer.embed_url}
              title={`${anime.title} Fragman`}
              className="w-full h-full"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
              allowFullScreen
            />
          </div>
        </div>
      )}

      {/* Characters */}
      {characters.length > 0 && (
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
          <h2 className="text-2xl text-white mb-4">Karakterler</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {characters.map((char, idx) => {
              const charImg = char.character?.images?.jpg?.image_url;
              const va = char.voice_actors?.[0];
              const vaImg = va?.person?.images?.jpg?.image_url;
              return (
                <div
                  key={idx}
                  className="flex items-center gap-4 bg-slate-800/40 rounded-lg p-4 border border-slate-700/50"
                >
                  <div className="flex items-center gap-3 flex-1 min-w-0">
                    {charImg ? (
                      <img
                        src={charImg}
                        alt={char.character.name}
                        className="w-14 h-14 rounded-full object-cover border-2 border-slate-600 flex-shrink-0"
                      />
                    ) : (
                      <div className="w-14 h-14 rounded-full bg-slate-700 flex items-center justify-center border-2 border-slate-600 flex-shrink-0">
                        <span className="text-gray-300 font-bold">
                          {char.character?.name?.charAt(0) || "?"}
                        </span>
                      </div>
                    )}
                    <div className="min-w-0">
                      <p className="text-white font-semibold truncate">{char.character?.name}</p>
                      <p className="text-xs text-purple-400">{char.role}</p>
                    </div>
                  </div>

                  {va?.person && (
                    <div className="flex items-center gap-3 flex-1 justify-end text-right min-w-0">
                      <div className="min-w-0">
                        <p className="text-white font-semibold truncate">{va.person.name}</p>
                        <p className="text-xs text-gray-400">{va.language}</p>
                      </div>
                      {vaImg ? (
                        <img
                          src={vaImg}
                          alt={va.person.name}
                          className="w-14 h-14 rounded-full object-cover border-2 border-slate-600 flex-shrink-0"
                        />
                      ) : (
                        <div className="w-14 h-14 rounded-full bg-slate-700 flex items-center justify-center border-2 border-slate-600 flex-shrink-0">
                          <span className="text-gray-300 font-bold">
                            {va.person.name.charAt(0)}
                          </span>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Opening/Ending Themes */}
      {anime.theme && (anime.theme.openings?.length > 0 || anime.theme.endings?.length > 0) && (
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
          <button
            onClick={() => setShowThemes(!showThemes)}
            className="w-full flex items-center justify-between text-white hover:text-purple-400 transition-colors"
          >
            <h2 className="text-2xl font-semibold flex items-center gap-2">
              <Music className="w-6 h-6 text-purple-400" />
              Açılış & Kapanış Müzikleri
            </h2>
            {showThemes ? <ChevronUp className="w-6 h-6" /> : <ChevronDown className="w-6 h-6" />}
          </button>

          {showThemes && (
            <div className="grid md:grid-cols-2 gap-6 mt-4">
              {anime.theme.openings && anime.theme.openings.length > 0 && (
                <div>
                  <h3 className="text-lg text-purple-400 mb-3">Açılış Müzikleri</h3>
                  <ul className="space-y-2">
                    {anime.theme.openings.map((opening, idx) => (
                      <li key={idx} className="text-sm text-gray-300 flex items-start gap-2">
                        <span className="text-purple-400 font-semibold">{idx + 1}.</span>
                        <span>{opening}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {anime.theme.endings && anime.theme.endings.length > 0 && (
                <div>
                  <h3 className="text-lg text-blue-400 mb-3">Kapanış Müzikleri</h3>
                  <ul className="space-y-2">
                    {anime.theme.endings.map((ending, idx) => (
                      <li key={idx} className="text-sm text-gray-300 flex items-start gap-2">
                        <span className="text-blue-400 font-semibold">{idx + 1}.</span>
                        <span>{ending}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Rating Section */}
      <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 sm:p-6 border border-purple-500/10">
        <div className="flex items-center justify-between gap-3 mb-4">
          <h2 className="text-xl sm:text-2xl text-white">Puanını Ver</h2>
          {userRating > 0 && (
            <button
              onClick={handleClearRating}
              disabled={actionLoading}
              className="flex items-center gap-1 px-3 py-1.5 text-xs sm:text-sm rounded-lg border border-slate-700 text-gray-300 hover:border-red-500/40 hover:text-red-300 transition-colors disabled:opacity-50"
            >
              <X className="w-3.5 h-3.5" />
              Puanı Kaldır
            </button>
          )}
        </div>
        <div className="flex gap-1.5 sm:gap-2 mb-4 justify-center sm:justify-start flex-wrap">
          {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((rating) => (
            <button
              key={rating}
              onMouseEnter={() => setHoveredRating(rating)}
              onMouseLeave={() => setHoveredRating(0)}
              onClick={() => handleRatingClick(rating)}
              disabled={actionLoading}
              className="group relative disabled:opacity-50 disabled:cursor-not-allowed flex-shrink-0"
            >
              <Star
                className={`w-7 h-7 sm:w-9 sm:h-9 transition-all ${
                  rating <= (hoveredRating || userRating)
                    ? "text-yellow-400 fill-yellow-400"
                    : "text-gray-600"
                }`}
              />
              <span className="absolute -bottom-5 sm:-bottom-6 left-1/2 -translate-x-1/2 text-xs sm:text-sm text-gray-400 opacity-0 group-hover:opacity-100 transition-opacity">
                {rating}
              </span>
            </button>
          ))}
        </div>
        {userRating > 0 && (
          <div className="mt-7">
            <p className="text-purple-400">
              Puanın: <span className="text-2xl font-semibold">{userRating}/10</span>
            </p>
          </div>
        )}
      </div>

      {/* Review Form */}
      <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 sm:p-6 border border-purple-500/10">
        <div className="flex items-center justify-between gap-3 mb-4">
          <h2 className="text-xl sm:text-2xl text-white">
            {userFilm?.kisisel_yorum ? "İncelemen" : "İnceleme Yaz"}
          </h2>
          {userFilm?.kisisel_yorum && !showReviewForm && (
            <button
              onClick={handleReviewDelete}
              disabled={actionLoading}
              className="px-3 py-1.5 text-sm rounded-lg border border-red-500/30 text-red-300 hover:bg-red-500/10 transition-colors disabled:opacity-50"
            >
              Yorumu Kaldır
            </button>
          )}
        </div>

        {userFilm?.kisisel_yorum && !showReviewForm && (
          <p className="text-gray-300 text-sm sm:text-base bg-slate-800/40 border border-slate-700/50 rounded-xl p-4 mb-4 break-words">
            {userFilm.kisisel_yorum}
          </p>
        )}

        {!showReviewForm ? (
          <button
            onClick={() => setShowReviewForm(true)}
            className="w-full py-3 bg-purple-500/20 hover:bg-purple-500/30 text-purple-400 rounded-xl transition-all border border-purple-500/30 text-sm sm:text-base"
          >
            {userFilm?.kisisel_yorum ? "İncelemeyi Düzenle" : "+ İnceleme Ekle"}
          </button>
        ) : (
          <div className="space-y-4">
            <textarea
              value={reviewText}
              onChange={(e) => setReviewText(e.target.value)}
              placeholder="Bu anime hakkındaki düşüncelerini paylaş..."
              className="w-full h-32 bg-slate-800/50 border border-purple-500/20 rounded-xl px-3 sm:px-4 py-3 text-white placeholder-gray-500 focus:outline-none focus:border-purple-500/50 text-sm sm:text-base"
            />
            <div className="flex gap-2 sm:gap-3">
              <button
                onClick={handleReviewSubmit}
                disabled={actionLoading || !reviewText.trim()}
                className="px-4 sm:px-6 py-2.5 sm:py-3 bg-purple-500 hover:bg-purple-600 text-white rounded-xl transition-all disabled:opacity-50 flex items-center gap-2 text-sm sm:text-base"
              >
                {actionLoading && <Loader2 className="w-4 h-4 animate-spin" />}
                Kaydet
              </button>
              <button
                onClick={() => {
                  setReviewText(userFilm?.kisisel_yorum || "");
                  setShowReviewForm(false);
                }}
                className="px-4 sm:px-6 py-2.5 sm:py-3 bg-slate-800/50 hover:bg-slate-700/50 text-gray-300 rounded-xl transition-all text-sm sm:text-base"
              >
                İptal
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Community Reviews */}
      <div className="space-y-4">
        <h2 className="text-xl sm:text-2xl text-white">İncelemeler ({reviews.length})</h2>
        {reviewsLoading ? (
          <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10 text-center">
            <Loader2 className="w-6 h-6 animate-spin mx-auto text-purple-400" />
          </div>
        ) : reviews.length === 0 ? (
          <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10 text-center">
            <p className="text-gray-400">Henüz inceleme yok. İlk inceleyen sen ol!</p>
          </div>
        ) : (
          reviews.map((review) => {
            const avatarUrl =
              review.user.picture ||
              `https://api.dicebear.com/7.x/avataaars/svg?seed=${encodeURIComponent(review.user.username)}`;
            const likeState = reviewLikes[review.id] || { count: 0, liked: false };
            return (
              <div
                key={review.id}
                className="bg-slate-900/50 backdrop-blur rounded-xl p-4 sm:p-6 border border-purple-500/10"
              >
                <div className="flex items-start gap-3 sm:gap-4">
                  <Link to={`/profile/${review.user.id}`}>
                    <img
                      src={avatarUrl}
                      alt={review.user.username}
                      className="w-10 h-10 sm:w-12 sm:h-12 rounded-full object-cover ring-2 ring-purple-500/30"
                    />
                  </Link>
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 sm:gap-3 mb-2">
                      <Link
                        to={`/profile/${review.user.id}`}
                        className="text-white hover:text-purple-400 transition-colors text-sm sm:text-base font-medium"
                      >
                        {review.user.display_name || review.user.username}
                      </Link>
                      {review.kisisel_puan && (
                        <div className="flex items-center gap-1">
                          <Star className="w-3 h-3 sm:w-4 sm:h-4 text-yellow-400 fill-yellow-400" />
                          <span className="text-yellow-400 text-sm">{review.kisisel_puan}/10</span>
                        </div>
                      )}
                      <span className="text-gray-500 text-xs sm:text-sm">
                        {formatDistanceToNow(parseUtcDate(review.izlenme_tarihi), {
                          addSuffix: true,
                          locale: tr,
                        })}
                      </span>
                    </div>
                    <p className="text-gray-300 mb-3 text-sm sm:text-base break-words">
                      {review.kisisel_yorum}
                    </p>
                    <button
                      onClick={() => handleToggleReviewLike(review.id)}
                      className={`flex items-center gap-1.5 transition-colors ${
                        likeState.liked ? "text-pink-400" : "text-gray-400 hover:text-pink-400"
                      }`}
                    >
                      <ThumbsUp className={`w-4 h-4 ${likeState.liked ? "fill-current" : ""}`} />
                      <span className="text-sm">{likeState.count}</span>
                    </button>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
