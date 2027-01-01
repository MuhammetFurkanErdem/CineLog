import { useState, useEffect, useCallback } from "react";
import { useParams, Link } from "react-router";
import {
  Star,
  Heart,
  Bookmark,
  Share2,
  ThumbsUp,
  Loader2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  X,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { tr } from "date-fns/locale";
import { toast } from "sonner";
import {
  movieService,
  socialService,
  externalService,
  jikanService,
  resolvePosterUrl,
  stripHtml,
  parseUtcDate,
  PLACEHOLDER_POSTER,
} from "../../utils/api";

interface TMDBMovie {
  id: number;
  title: string;
  poster_path: string | null;
  release_date: string | null;
  overview: string | null;
  vote_average: number | null;
  runtime?: number;
  genres?: { id: number; name: string }[];
  cast?: { id: number; name: string; character: string; profile_path: string | null }[];
  director?: { id: number; name: string; profile_path: string | null };
  watch_providers?: {
    link?: string | null;
    flatrate: { logo_path: string; provider_name: string }[];
    buy: { logo_path: string; provider_name: string }[];
    rent: { logo_path: string; provider_name: string }[];
  };
}

interface SimilarMovie {
  id: number;
  title: string;
  poster_path: string | null;
  release_date: string | null;
  vote_average: number | null;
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

interface TVShowData {
  id?: number;
  name?: string;
  status?: string;
  premiered?: string;
  ended?: string;
  network?: { name: string };
  rating?: { average: number };
  genres?: string[];
  summary?: string;
  image?: { medium: string; original: string };
  _embedded?: {
    cast?: Array<{
      person: { id: number; name: string; image?: { medium: string } };
      character: { id: number; name: string; image?: { medium: string } };
    }>;
    episodes?: Array<{
      id: number;
      name: string;
      season: number;
      number: number;
      airdate?: string;
      runtime?: number;
      summary?: string;
    }>;
  };
}

interface AnimeData {
  mal_id?: number;
  title?: string;
  title_english?: string;
  status?: string;
  aired?: { from: string; to: string };
  episodes?: number;
  duration?: string;
  rating?: string;
  score?: number;
  studios?: Array<{ name: string }>;
  genres?: Array<{ name: string }>;
  synopsis?: string;
  images?: { jpg: { image_url: string; large_image_url: string } };
  characters?: Array<{
    character: {
      mal_id: number;
      name: string;
      images?: { jpg: { image_url: string } };
    };
    role: string;
    voice_actors?: Array<{
      person: {
        mal_id?: number;
        name: string;
        images?: { jpg: { image_url: string } };
      };
      language: string;
    }>;
  }>;
  staff?: Array<{
    person: {
      mal_id?: number;
      name: string;
      images?: { jpg: { image_url: string } };
    };
    positions?: string[];
  }>;
}

interface MovieReview {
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

interface ReviewLikeState {
  count: number;
  liked: boolean;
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

export function MovieDetail() {
  const { movieId } = useParams();

  const [movie, setMovie] = useState<TMDBMovie | null>(null);
  const [similarMovies, setSimilarMovies] = useState<SimilarMovie[]>([]);
  const [userFilm, setUserFilm] = useState<UserFilm | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  const [externalData, setExternalData] = useState<TVShowData | AnimeData | null>(null);
  const [showEpisodes, setShowEpisodes] = useState(false);

  const [userRating, setUserRating] = useState(0);
  const [hoveredRating, setHoveredRating] = useState(0);
  const [isWatched, setIsWatched] = useState(false);
  const [isFavorite, setIsFavorite] = useState(false);
  const [isInWatchlist, setIsInWatchlist] = useState(false);
  const [reviewText, setReviewText] = useState("");
  const [showReviewForm, setShowReviewForm] = useState(false);

  const [movieReviews, setMovieReviews] = useState<MovieReview[]>([]);
  const [reviewsLoading, setReviewsLoading] = useState(false);
  const [reviewLikes, setReviewLikes] = useState<Record<number, ReviewLikeState>>({});

  const syncFromUserFilm = useCallback((film: UserFilm | null) => {
    setUserFilm(film);
    setIsWatched(Boolean(film?.izlendi));
    setIsFavorite(Boolean(film?.is_favorite));
    setIsInWatchlist(Boolean(film?.is_watchlist));
    setUserRating(film?.kisisel_puan || 0);
    setReviewText(film?.kisisel_yorum || "");
  }, []);

  const refreshReviews = useCallback(async (tmdbId: number) => {
    setReviewsLoading(true);
    try {
      const reviews: MovieReview[] = await movieService.getMovieReviews(tmdbId, "movie");
      setMovieReviews(reviews);

      if (reviews.length > 0) {
        const interactions = await Promise.all(
          reviews.map((review) =>
            socialService
              .getActivityInteractions(review.id)
              .then((data) => ({
                id: review.id,
                count: data?.like_count || 0,
                liked: Boolean(data?.is_liked_by_me),
              }))
              .catch(() => ({ id: review.id, count: 0, liked: false }))
          )
        );
        const likeMap: Record<number, ReviewLikeState> = {};
        for (const item of interactions) {
          likeMap[item.id] = { count: item.count, liked: item.liked };
        }
        setReviewLikes(likeMap);
      } else {
        setReviewLikes({});
      }
    } catch {
      setMovieReviews([]);
      setReviewLikes({});
    } finally {
      setReviewsLoading(false);
    }
  }, []);

  // Load TMDB movie details, user's backend record, and similar movies
  useEffect(() => {
    const fetchMovieData = async () => {
      if (!movieId) return;
      const numericId = parseInt(movieId, 10);
      if (Number.isNaN(numericId)) {
        setError("Geçersiz film kimliği");
        setLoading(false);
        return;
      }

      setLoading(true);
      setError(null);
      setExternalData(null);
      setShowReviewForm(false);

      try {
        const [tmdbMovie, similarList, userMovies] = await Promise.all([
          movieService.getMovieDetails(numericId),
          movieService.getSimilarMovies(numericId, 10).catch(() => []),
          movieService.getUserMovies("movie").catch(() => []),
        ]);

        setMovie(tmdbMovie);
        setSimilarMovies(similarList || []);

        const existingFilm = (userMovies || []).find(
          (f: UserFilm) => f.tmdb_id === numericId && (f.media_type || "movie") === "movie"
        );
        syncFromUserFilm(existingFilm || null);
      } catch (err: any) {
        setError(err.response?.data?.detail || "Film yüklenirken hata oluştu");
      } finally {
        setLoading(false);
      }
    };

    fetchMovieData();
  }, [movieId, syncFromUserFilm]);

  // Fetch community reviews
  useEffect(() => {
    if (!movieId) return;
    const numericId = parseInt(movieId, 10);
    if (!Number.isNaN(numericId)) {
      refreshReviews(numericId);
    }
  }, [movieId, refreshReviews]);

  // Optional external metadata for animation / TV-movie crossovers
  useEffect(() => {
    const fetchExternalData = async () => {
      if (!movie || !movie.title) return;

      try {
        const genreNames = movie.genres?.map((g) => g.name.toLowerCase()) || [];
        const isAnime =
          (genreNames.includes("animation") || genreNames.includes("animasyon")) &&
          (movie.title.toLowerCase().includes("anime") || genreNames.includes("anime"));
        const isTVShow =
          genreNames.includes("tv") ||
          genreNames.includes("tv filmi") ||
          movie.title.toLowerCase().includes("series") ||
          movie.title.toLowerCase().includes("season");

        if (isAnime) {
          const animeData = await jikanService.getEnrichedAnimeData(movie.title);
          if (animeData) setExternalData(animeData);
        } else if (isTVShow) {
          const tvData = await externalService.getEnrichedTVData(movie.title);
          if (tvData) setExternalData(tvData);
        }
      } catch {
        // Optional metadata; ignore failures silently
      }
    };

    fetchExternalData();
  }, [movie]);

  const buildBasePayload = () => {
    if (!movie) return {};
    return {
      tmdb_id: movie.id,
      media_type: "movie",
      title: movie.title,
      poster_path: movie.poster_path,
      release_date: movie.release_date,
      overview: movie.overview,
      genres: movie.genres?.map((g) => g.name) || [],
      runtime_minutes: movie.runtime || null,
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
    if (!movie || actionLoading) return;
    const nextState = !isWatched;
    setActionLoading(true);

    try {
      if (userFilm) {
        const updated = await movieService.updateMovie(userFilm.id, { izlendi: nextState });
        await cleanupIfOrphan(updated);
      } else if (nextState) {
        const created = await movieService.addMovie({
          ...buildBasePayload(),
          izlendi: true,
        });
        syncFromUserFilm(created);
      }
      toast.success(nextState ? "İzlendi olarak işaretlendi" : "İzlendi işareti kaldırıldı");
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "İzleme durumu güncellenemedi");
    } finally {
      setActionLoading(false);
    }
  };

  const handleFavoriteClick = async () => {
    if (!movie || actionLoading) return;
    const nextState = !isFavorite;
    setActionLoading(true);

    try {
      if (userFilm) {
        const updated = await movieService.updateMovie(userFilm.id, { is_favorite: nextState });
        await cleanupIfOrphan(updated);
      } else if (nextState) {
        const created = await movieService.addMovie({
          ...buildBasePayload(),
          is_favorite: true,
        });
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
    if (!movie || actionLoading) return;
    const nextState = !isInWatchlist;
    setActionLoading(true);

    try {
      if (userFilm) {
        const updated = await movieService.updateMovie(userFilm.id, { is_watchlist: nextState });
        await cleanupIfOrphan(updated);
      } else if (nextState) {
        const created = await movieService.addMovie({
          ...buildBasePayload(),
          is_watchlist: true,
        });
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
    if (!movie || actionLoading) return;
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
    if (!movie || !userFilm || actionLoading) return;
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
    if (!movie || actionLoading || !reviewText.trim()) return;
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
      await refreshReviews(movie.id);
    } catch (err: any) {
      toast.error(err.response?.data?.detail || "İnceleme paylaşılamadı");
    } finally {
      setActionLoading(false);
    }
  };

  const handleReviewDelete = async () => {
    if (!movie || actionLoading || !userFilm) return;
    setActionLoading(true);

    try {
      const updated = await movieService.updateMovie(userFilm.id, { kisisel_yorum: null });
      await cleanupIfOrphan(updated);
      setShowReviewForm(false);
      toast.success("İnceleme kaldırıldı");
      await refreshReviews(movie.id);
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
      [reviewId]: {
        liked: nextLiked,
        count: Math.max(0, current.count + (nextLiked ? 1 : -1)),
      },
    }));

    try {
      if (nextLiked) {
        await socialService.likeActivity(reviewId);
      } else {
        await socialService.unlikeActivity(reviewId);
      }
    } catch {
      setReviewLikes((prev) => ({ ...prev, [reviewId]: current }));
      toast.error("Beğeni işlemi tamamlanamadı");
    }
  };

  const handleShare = async () => {
    if (!movie) return;
    if (navigator.share) {
      try {
        await navigator.share({
          title: movie.title,
          text: `${movie.title} filmini CineLog'da keşfet!`,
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
        <span className="ml-2 text-gray-400">Film yükleniyor...</span>
      </div>
    );
  }

  if (error || !movie) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-400">{error || "Film bulunamadı"}</p>
        <Link
          to="/discover"
          className="mt-4 inline-block px-6 py-3 bg-purple-500 hover:bg-purple-600 text-white rounded-xl transition-all"
        >
          Keşfet Sayfasına Dön
        </Link>
      </div>
    );
  }

  const posterUrl = resolvePosterUrl(movie.poster_path);
  const releaseYear = movie.release_date ? new Date(movie.release_date).getFullYear() : null;
  const watchLink =
    movie.watch_providers?.link || `https://www.themoviedb.org/movie/${movie.id}/watch?locale=TR`;
  const flatrateProviders = movie.watch_providers?.flatrate || [];
  const buyRentProviders = [
    ...(movie.watch_providers?.rent || []),
    ...(movie.watch_providers?.buy || []),
  ].filter(
    (provider, index, self) =>
      index === self.findIndex((p) => p.provider_name === provider.provider_name)
  );

  const getProviderStyle = (name: string) => {
    const lower = name.toLowerCase();
    if (lower.includes("netflix")) return "bg-[#E50914] hover:bg-[#c40812]";
    if (lower.includes("disney")) return "bg-[#113ccf] hover:bg-[#0d2f9f]";
    if (lower.includes("prime") || lower.includes("amazon")) return "bg-[#00A8E1] hover:bg-[#0095c9]";
    if (lower.includes("apple")) return "bg-black hover:bg-gray-900 border border-slate-700";
    if (lower.includes("mubi")) return "bg-[#0b1f3a] hover:bg-[#143057]";
    return "bg-slate-700 hover:bg-slate-600";
  };

  return (
    <div className="space-y-8 overflow-x-hidden">
      {/* Hero Section */}
      <div className="relative">
        <div className="flex flex-col md:flex-row gap-4 sm:gap-8">
          {/* Left Column: Poster & Watch Providers */}
          <div className="flex-shrink-0 w-full md:w-[300px] space-y-4">
            <img
              src={posterUrl}
              alt={movie.title}
              onError={(e) => {
                (e.currentTarget as HTMLImageElement).src = PLACEHOLDER_POSTER;
              }}
              className="w-full max-w-[250px] mx-auto md:max-w-none rounded-xl object-cover shadow-2xl"
            />

            {flatrateProviders.length > 0 && (
              <div className="w-full space-y-2">
                {flatrateProviders.slice(0, 3).map((provider, index) => (
                  <a
                    key={index}
                    href={watchLink}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={`w-full h-12 rounded-lg font-medium text-white shadow-lg transition-all hover:shadow-xl flex items-center justify-center gap-2 px-3 ${getProviderStyle(provider.provider_name)}`}
                  >
                    <img
                      src={`https://image.tmdb.org/t/p/original${provider.logo_path}`}
                      alt={provider.provider_name}
                      className="w-6 h-6 rounded"
                    />
                    <span className="truncate">{provider.provider_name}</span>
                    <ExternalLink className="w-3.5 h-3.5 opacity-80 flex-shrink-0" />
                  </a>
                ))}
              </div>
            )}

            {flatrateProviders.length === 0 && buyRentProviders.length > 0 && (
              <div className="bg-slate-900/60 border border-purple-500/15 rounded-xl p-3 space-y-2">
                <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider">
                  Kiralama / Satın Alma (TR)
                </p>
                <div className="flex flex-wrap gap-2">
                  {buyRentProviders.slice(0, 4).map((provider, idx) => (
                    <a
                      key={idx}
                      href={watchLink}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-xs text-gray-200 transition-colors"
                    >
                      <img
                        src={`https://image.tmdb.org/t/p/original${provider.logo_path}`}
                        alt={provider.provider_name}
                        className="w-4 h-4 rounded"
                      />
                      <span>{provider.provider_name}</span>
                    </a>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Right Column: Content */}
          <div className="flex-1 min-w-0 flex flex-col space-y-5">
            <div>
              <h1 className="text-3xl md:text-4xl font-bold text-white leading-tight mb-2 break-words">
                {movie.title}
              </h1>

              <div className="flex items-center gap-3 text-sm text-gray-400 flex-wrap">
                {releaseYear && <span>{releaseYear}</span>}
                {releaseYear && movie.runtime ? <span>•</span> : null}
                {movie.runtime ? <span>{movie.runtime} dk</span> : null}
                {(releaseYear || movie.runtime) && movie.vote_average ? <span>•</span> : null}
                {movie.vote_average ? (
                  <div className="flex items-center gap-1.5">
                    <Star className="w-4 h-4 text-yellow-400 fill-yellow-400" />
                    <span className="text-yellow-400 font-medium">
                      {movie.vote_average.toFixed(1)}
                    </span>
                  </div>
                ) : null}
              </div>
            </div>

            {movie.genres && movie.genres.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {movie.genres.map((genre) => (
                  <span
                    key={genre.id}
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
                  isInWatchlist
                    ? "bg-blue-500/20 border-blue-500/50 text-blue-400"
                    : "bg-slate-800/30 border-slate-700 text-gray-400 hover:border-blue-400/50 hover:text-blue-400"
                }`}
              >
                <Bookmark className={`w-5 h-5 ${isInWatchlist ? "fill-current" : ""}`} />
              </button>

              <button
                onClick={handleShare}
                title="Paylaş"
                className="p-2.5 rounded-lg bg-slate-800/30 border border-slate-700 text-gray-400 hover:border-slate-600 hover:text-white transition-all"
              >
                <Share2 className="w-5 h-5" />
              </button>
            </div>

            {movie.overview && (
              <div className="space-y-2">
                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">
                  ÖZET
                </h3>
                <p className="text-base text-gray-300 leading-relaxed break-words">
                  {movie.overview}
                </p>
              </div>
            )}

            {movie.director && (
              <div className="flex items-center gap-2 text-sm">
                <span className="text-gray-500">Yönetmen:</span>
                <span className="text-white font-medium">{movie.director.name}</span>
              </div>
            )}

            {movie.cast && movie.cast.length > 0 && (
              <div className="space-y-3 min-w-0">
                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">
                  BAŞROL OYUNCULARI
                </h3>
                <div className="flex gap-4 overflow-x-auto pb-2 scrollbar-thin scrollbar-thumb-slate-700 scrollbar-track-transparent">
                  {movie.cast.slice(0, 8).map((actor) => (
                    <div key={actor.id} className="flex-shrink-0 text-center" style={{ width: "80px" }}>
                      {actor.profile_path ? (
                        <img
                          src={`https://image.tmdb.org/t/p/w185${actor.profile_path}`}
                          alt={actor.name}
                          className="w-14 h-14 rounded-full object-cover mx-auto mb-2 border-2 border-slate-700"
                        />
                      ) : (
                        <div className="w-14 h-14 rounded-full bg-slate-800 flex items-center justify-center mx-auto mb-2 border-2 border-slate-700">
                          <span className="text-gray-500 text-lg font-bold">
                            {actor.name.charAt(0)}
                          </span>
                        </div>
                      )}
                      <p className="text-xs text-white font-semibold leading-tight truncate" title={actor.name}>
                        {actor.name.split(" ").slice(0, 2).join(" ")}
                      </p>
                      <p className="text-[10px] text-gray-500 truncate mt-0.5" title={actor.character}>
                        {actor.character}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {externalData && "_embedded" in externalData && externalData._embedded?.cast && (
              <div className="space-y-3 min-w-0">
                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">
                  OYUNCULAR (TVMaze)
                </h3>
                <div className="flex gap-4 overflow-x-auto pb-2 scrollbar-thin scrollbar-thumb-slate-700 scrollbar-track-transparent">
                  {externalData._embedded.cast.slice(0, 10).map((castMember, idx) => (
                    <div key={idx} className="flex-shrink-0 text-center" style={{ width: "80px" }}>
                      {castMember.person?.image?.medium ? (
                        <img
                          src={castMember.person.image.medium}
                          alt={castMember.person.name}
                          className="w-14 h-14 rounded-full object-cover mx-auto mb-2 border-2 border-slate-700"
                        />
                      ) : (
                        <div className="w-14 h-14 rounded-full bg-slate-800 flex items-center justify-center mx-auto mb-2 border-2 border-slate-700">
                          <span className="text-gray-500 text-lg font-bold">
                            {castMember.person?.name?.charAt(0) || "?"}
                          </span>
                        </div>
                      )}
                      <p className="text-xs text-white font-semibold leading-tight truncate" title={castMember.person?.name}>
                        {castMember.person?.name?.split(" ").slice(0, 2).join(" ")}
                      </p>
                      <p className="text-[10px] text-gray-500 truncate mt-0.5" title={castMember.character?.name}>
                        {castMember.character?.name}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {externalData && "characters" in externalData && externalData.characters && externalData.characters.length > 0 && (
              <div className="space-y-3 min-w-0">
                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">
                  KARAKTERLER & SESLENDİRME
                </h3>
                <div className="flex gap-4 overflow-x-auto pb-2 scrollbar-thin scrollbar-thumb-slate-700 scrollbar-track-transparent">
                  {externalData.characters.slice(0, 12).map((char, idx) => (
                    <div
                      key={idx}
                      className="flex-shrink-0 bg-slate-800/30 rounded-lg p-3 border border-slate-700/50"
                      style={{ width: "180px" }}
                    >
                      <div className="flex items-start gap-3">
                        <div className="flex-shrink-0">
                          {char.character?.images?.jpg?.image_url ? (
                            <img
                              src={char.character.images.jpg.image_url}
                              alt={char.character.name}
                              className="w-16 h-16 rounded-full object-cover border-2 border-slate-600"
                            />
                          ) : (
                            <div className="w-16 h-16 rounded-full bg-slate-700 flex items-center justify-center border-2 border-slate-600">
                              <span className="text-gray-400 text-lg font-bold">
                                {char.character?.name?.charAt(0) || "?"}
                              </span>
                            </div>
                          )}
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="text-xs text-white font-semibold leading-tight truncate mb-1" title={char.character?.name}>
                            {char.character?.name}
                          </p>
                          <p className="text-[10px] text-purple-400 truncate mb-2" title={char.role}>
                            {char.role}
                          </p>
                          {char.voice_actors && char.voice_actors.length > 0 && char.voice_actors[0]?.person && (
                            <div className="pt-2 border-t border-slate-600/50">
                              <p className="text-[9px] text-gray-500 uppercase mb-0.5">CV</p>
                              <p className="text-[10px] text-gray-300 truncate font-medium" title={char.voice_actors[0].person.name}>
                                {char.voice_actors[0].person.name}
                              </p>
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {externalData && (
              <div className="flex flex-wrap gap-2">
                {"status" in externalData && externalData.status && (
                  <span className="text-xs px-3 py-1.5 rounded-md bg-blue-500/20 text-blue-300 border border-blue-500/30">
                    📺 {externalData.status}
                  </span>
                )}
                {"network" in externalData && externalData.network?.name && (
                  <span className="text-xs px-3 py-1.5 rounded-md bg-purple-500/20 text-purple-300 border border-purple-500/30">
                    🎬 {externalData.network.name}
                  </span>
                )}
                {"episodes" in externalData && externalData.episodes && (
                  <span className="text-xs px-3 py-1.5 rounded-md bg-green-500/20 text-green-300 border border-green-500/30">
                    📺 {externalData.episodes} Bölüm
                  </span>
                )}
                {"score" in externalData && externalData.score && (
                  <span className="text-xs px-3 py-1.5 rounded-md bg-yellow-500/20 text-yellow-300 border border-yellow-500/30">
                    ⭐ {externalData.score}/10 (MAL)
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* External Data - Episodes */}
      {externalData && "_embedded" in externalData && externalData._embedded?.episodes && externalData._embedded.episodes.length > 0 && (
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
          <button
            onClick={() => setShowEpisodes(!showEpisodes)}
            className="w-full flex items-center justify-between text-white hover:text-purple-400 transition-colors"
          >
            <h2 className="text-2xl font-semibold">
              Bölümler ({externalData._embedded.episodes.length})
            </h2>
            {showEpisodes ? <ChevronUp className="w-6 h-6" /> : <ChevronDown className="w-6 h-6" />}
          </button>

          {showEpisodes && (
            <div className="mt-4 space-y-2 max-h-96 overflow-y-auto scrollbar-thin scrollbar-thumb-slate-700 scrollbar-track-transparent">
              {externalData._embedded.episodes.map((episode) => (
                <div
                  key={episode.id}
                  className="p-4 bg-slate-800/40 rounded-lg border border-slate-700/50 hover:border-purple-500/30 transition-all"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-sm font-semibold text-purple-400">
                          S{episode.season}E{episode.number}
                        </span>
                        <span className="text-white font-medium">{episode.name}</span>
                      </div>
                      {episode.summary && (
                        <p className="text-sm text-gray-400 line-clamp-2">
                          {stripHtml(episode.summary)}
                        </p>
                      )}
                    </div>
                    <div className="flex flex-col items-end text-xs text-gray-500 gap-1 flex-shrink-0">
                      {episode.airdate && (
                        <span>{new Date(episode.airdate).toLocaleDateString("tr-TR")}</span>
                      )}
                      {episode.runtime && <span>{episode.runtime} dk</span>}
                    </div>
                  </div>
                </div>
              ))}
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

      {/* Review Section */}
      <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 sm:p-6 border border-purple-500/10">
        <div className="flex items-center justify-between gap-3 mb-4">
          <h2 className="text-xl sm:text-2xl text-white">
            {userFilm?.kisisel_yorum ? "İncelemen" : "İnceleme Yaz"}
          </h2>
          {userFilm?.kisisel_yorum && !showReviewForm && (
            <button
              onClick={handleReviewDelete}
              disabled={actionLoading}
              className="px-3 py-1.5 text-sm rounded-lg border border-red-500/30 text-red-300 hover:bg-red-500/10 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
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
              placeholder="Düşüncelerini paylaş..."
              className="w-full h-32 bg-slate-800/50 border border-purple-500/20 rounded-xl px-3 sm:px-4 py-3 text-white placeholder-gray-500 focus:outline-none focus:border-purple-500/50 text-sm sm:text-base"
            />
            <div className="flex gap-2 sm:gap-3">
              <button
                onClick={handleReviewSubmit}
                disabled={actionLoading || !reviewText.trim()}
                className="px-4 sm:px-6 py-2.5 sm:py-3 bg-purple-500 hover:bg-purple-600 text-white rounded-xl transition-all disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 text-sm sm:text-base"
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
        <h2 className="text-xl sm:text-2xl text-white">
          İncelemeler ({movieReviews.length})
        </h2>
        {reviewsLoading ? (
          <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 sm:p-6 border border-purple-500/10 text-center">
            <Loader2 className="w-6 h-6 animate-spin mx-auto text-purple-400" />
          </div>
        ) : movieReviews.length === 0 ? (
          <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 sm:p-6 border border-purple-500/10 text-center">
            <p className="text-gray-400">Henüz inceleme yok. İlk inceleyen sen ol!</p>
          </div>
        ) : (
          movieReviews.map((review) => {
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
                    <div className="flex items-center gap-4">
                      <button
                        onClick={() => handleToggleReviewLike(review.id)}
                        className={`flex items-center gap-1.5 transition-colors ${
                          likeState.liked
                            ? "text-pink-400"
                            : "text-gray-400 hover:text-pink-400"
                        }`}
                      >
                        <ThumbsUp className={`w-4 h-4 ${likeState.liked ? "fill-current" : ""}`} />
                        <span className="text-sm">{likeState.count}</span>
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Similar Movies */}
      {similarMovies.length > 0 && (
        <div className="space-y-4">
          <h2 className="text-xl sm:text-2xl text-white">Benzer Filmler</h2>
          <div className="flex gap-4 overflow-x-auto pb-3 scrollbar-thin scrollbar-thumb-slate-700 scrollbar-track-transparent">
            {similarMovies.map((sim) => (
              <Link
                key={sim.id}
                to={`/movie/${sim.id}`}
                className="flex-shrink-0 w-36 sm:w-40 group bg-slate-900/60 border border-purple-500/15 hover:border-purple-500/40 rounded-xl overflow-hidden transition-all"
              >
                <div className="relative aspect-[2/3] overflow-hidden bg-slate-800">
                  <img
                    src={resolvePosterUrl(sim.poster_path)}
                    alt={sim.title}
                    onError={(e) => {
                      (e.currentTarget as HTMLImageElement).src = PLACEHOLDER_POSTER;
                    }}
                    className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                  />
                  {sim.vote_average ? (
                    <div className="absolute top-2 right-2 bg-black/75 backdrop-blur px-1.5 py-0.5 rounded flex items-center gap-1 text-xs">
                      <Star className="w-3 h-3 text-yellow-400 fill-yellow-400" />
                      <span className="text-white font-medium">{sim.vote_average.toFixed(1)}</span>
                    </div>
                  ) : null}
                </div>
                <div className="p-2.5">
                  <p className="text-sm text-white font-medium truncate group-hover:text-purple-400 transition-colors">
                    {sim.title}
                  </p>
                  {sim.release_date && (
                    <p className="text-xs text-gray-500 mt-0.5">
                      {new Date(sim.release_date).getFullYear()}
                    </p>
                  )}
                </div>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
