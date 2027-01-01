import { Link } from "react-router";
import {
  Heart,
  MessageCircle,
  Star,
  Users,
  User as UserIcon,
  Globe,
  Send,
  X,
  Pencil,
  Check,
  Sparkles,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { tr } from "date-fns/locale";
import { useEffect, useState, useCallback, useRef } from "react";
import {
  userService,
  socialService,
  aiService,
  resolvePosterUrl,
  parseUtcDate,
} from "../../utils/api";
import { toast } from "sonner";

interface User {
  id: number;
  username: string;
  display_name?: string | null;
  bio?: string | null;
  picture?: string | null;
}

interface Film {
  id: number;
  tmdb_id: number;
  media_type?: "movie" | "series" | "anime";
  title: string;
  poster_path?: string | null;
  release_date?: string | null;
  kisisel_puan?: number | null;
  kisisel_yorum?: string | null;
  izlenme_tarihi: string;
  is_favorite: boolean;
  is_watchlist: boolean;
}

interface FeedItem {
  user: User;
  film: Film;
  like_count?: number;
  comment_count?: number;
  is_liked_by_me?: boolean;
  activity_type?: string;
}

interface UserStats {
  total_movies: number;
  total_series: number;
  total_animes?: number;
  total_reviews: number;
  total_followers: number;
  badges?: Array<{
    name: string;
    rarity: "legendary" | "rare" | "common";
  }>;
}

interface CommentItem {
  id: number;
  user_id: number;
  film_id: number;
  content: string;
  created_at: string;
  user: User;
}

interface ActivityInteraction {
  like_count: number;
  comment_count: number;
  is_liked_by_me: boolean;
  commentsLoaded: boolean;
  comments: CommentItem[];
}

interface RecommendedMovie {
  id: number;
  title: string;
  poster_path?: string | null;
  vote_average?: number;
  release_date?: string;
}

function getDetailPath(film: Film): string {
  if (film.media_type === "series") return `/series/tv-${film.tmdb_id}`;
  if (film.media_type === "anime") return `/anime/anime-${film.tmdb_id}`;
  return `/movie/${film.tmdb_id}`;
}

function getActivityVerb(activityType?: string): string {
  switch (activityType) {
    case "reviewed":
      return "inceledi";
    case "favorited":
      return "favoriledi";
    case "rated":
      return "puanladı";
    default:
      return "izledi";
  }
}

export function Home() {
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [stats, setStats] = useState<UserStats>({
    total_movies: 0,
    total_series: 0,
    total_animes: 0,
    total_reviews: 0,
    total_followers: 0,
    badges: [],
  });
  const [weeklyMovies, setWeeklyMovies] = useState(0);
  const [feed, setFeed] = useState<FeedItem[]>([]);
  const [recommendations, setRecommendations] = useState<RecommendedMovie[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [feedSource, setFeedSource] = useState<"all" | "friends" | "me">("all");
  const [feedLoading, setFeedLoading] = useState(false);

  const [interactions, setInteractions] = useState<Record<number, ActivityInteraction>>({});
  const [likeLoading, setLikeLoading] = useState<number | null>(null);
  const [commentInput, setCommentInput] = useState<Record<number, string>>({});
  const [showComments, setShowComments] = useState<number | null>(null);
  const [commentLoading, setCommentLoading] = useState<number | null>(null);
  const [editingComment, setEditingComment] = useState<number | null>(null);
  const [editCommentText, setEditCommentText] = useState<string>("");

  const isFirstSourceEffect = useRef(true);

  const seedInteractionsFromFeed = useCallback((items: FeedItem[]) => {
    setInteractions((prev) => {
      const next: Record<number, ActivityInteraction> = {};
      for (const item of items) {
        const existing = prev[item.film.id];
        next[item.film.id] = {
          like_count: item.like_count ?? existing?.like_count ?? 0,
          comment_count: item.comment_count ?? existing?.comment_count ?? 0,
          is_liked_by_me: item.is_liked_by_me ?? existing?.is_liked_by_me ?? false,
          commentsLoaded: existing?.commentsLoaded ?? false,
          comments: existing?.comments ?? [],
        };
      }
      return next;
    });
  }, []);

  const refreshInteractions = useCallback(async (filmId: number) => {
    try {
      const interaction = await socialService.getActivityInteractions(filmId);
      setInteractions((prev) => ({
        ...prev,
        [filmId]: {
          like_count: interaction.like_count,
          comment_count: interaction.comment_count,
          is_liked_by_me: interaction.is_liked_by_me,
          commentsLoaded: true,
          comments: interaction.comments || [],
        },
      }));
    } catch {
      // Ignore individual interaction load errors
    }
  }, []);

  const getBadgeStyle = (rarity: "legendary" | "rare" | "common") => {
    switch (rarity) {
      case "legendary":
        return "bg-gradient-to-br from-yellow-500/30 to-amber-600/30 border-yellow-500/50 text-yellow-300 shadow-yellow-500/20 shadow-lg";
      case "rare":
        return "bg-gradient-to-br from-purple-500/25 to-pink-500/25 border-purple-400/40 text-purple-200 shadow-purple-500/15 shadow-md";
      case "common":
        return "bg-gradient-to-br from-slate-600/25 to-slate-700/25 border-slate-500/40 text-slate-300 shadow-slate-500/10 shadow-sm";
    }
  };

  const fetchFeed = useCallback(
    async (source: "all" | "friends" | "me") => {
      try {
        setFeedLoading(true);
        const feedResponse: FeedItem[] = await socialService.getFeed(20, source);
        setFeed(feedResponse);
        seedInteractionsFromFeed(feedResponse);
      } catch {
        toast.error("Aktivite akışı yüklenemedi");
      } finally {
        setFeedLoading(false);
      }
    },
    [seedInteractionsFromFeed]
  );

  const loadInitialData = useCallback(async () => {
    setLoadError(null);
    try {
      const [userResponse, statsResponse, weeklyCount, feedResponse, recsResponse] =
        await Promise.all([
          userService.getUserProfile(),
          userService.getUserStats(),
          socialService.getWeeklyMovieCount(),
          socialService.getFeed(20, "all"),
          aiService.getPersonalizedRecommendations(10).catch(() => []),
        ]);

      setCurrentUser(userResponse);
      setStats(statsResponse);
      setWeeklyMovies(weeklyCount);
      setFeed(feedResponse);
      seedInteractionsFromFeed(feedResponse);
      setRecommendations(Array.isArray(recsResponse) ? recsResponse : []);
    } catch {
      setLoadError("Veriler yüklenirken bir hata oluştu.");
    } finally {
      setLoading(false);
    }
  }, [seedInteractionsFromFeed]);

  useEffect(() => {
    loadInitialData();
  }, [loadInitialData]);

  useEffect(() => {
    if (isFirstSourceEffect.current) {
      isFirstSourceEffect.current = false;
      return;
    }
    fetchFeed(feedSource);
  }, [feedSource, fetchFeed]);

  const handleToggleComments = async (filmId: number) => {
    if (showComments === filmId) {
      setShowComments(null);
      return;
    }
    setShowComments(filmId);
    if (!interactions[filmId]?.commentsLoaded) {
      await refreshInteractions(filmId);
    }
  };

  const handleLike = async (filmId: number) => {
    try {
      setLikeLoading(filmId);
      const currentInteraction = interactions[filmId];

      if (currentInteraction?.is_liked_by_me) {
        await socialService.unlikeActivity(filmId);
        setInteractions((prev) => ({
          ...prev,
          [filmId]: {
            ...prev[filmId],
            like_count: Math.max(0, (prev[filmId]?.like_count || 1) - 1),
            is_liked_by_me: false,
          },
        }));
      } else {
        await socialService.likeActivity(filmId);
        setInteractions((prev) => ({
          ...prev,
          [filmId]: {
            ...(prev[filmId] || {
              like_count: 0,
              comment_count: 0,
              is_liked_by_me: false,
              commentsLoaded: false,
              comments: [],
            }),
            like_count: (prev[filmId]?.like_count || 0) + 1,
            is_liked_by_me: true,
          },
        }));
      }
    } catch {
      toast.error("Beğeni işlemi başarısız");
    } finally {
      setLikeLoading(null);
    }
  };

  const handleAddComment = async (filmId: number) => {
    const content = commentInput[filmId]?.trim();
    if (!content) return;

    try {
      setCommentLoading(filmId);
      const newComment = await socialService.addComment(filmId, content);

      setInteractions((prev) => ({
        ...prev,
        [filmId]: {
          ...(prev[filmId] || {
            like_count: 0,
            comment_count: 0,
            is_liked_by_me: false,
            commentsLoaded: true,
            comments: [],
          }),
          comment_count: (prev[filmId]?.comment_count || 0) + 1,
          commentsLoaded: true,
          comments: [newComment, ...(prev[filmId]?.comments || [])],
        },
      }));

      setCommentInput((prev) => ({ ...prev, [filmId]: "" }));
      toast.success("Yorum eklendi");
    } catch {
      toast.error("Yorum eklenemedi");
    } finally {
      setCommentLoading(null);
    }
  };

  const handleDeleteComment = async (filmId: number, commentId: number) => {
    try {
      setCommentLoading(commentId);
      await socialService.deleteComment(commentId);
      await refreshInteractions(filmId);
      if (editingComment === commentId) {
        setEditingComment(null);
        setEditCommentText("");
      }
      toast.success("Yorum silindi");
    } catch {
      toast.error("Yorum silinemedi");
    } finally {
      setCommentLoading(null);
    }
  };

  const handleStartEditComment = (commentId: number, currentContent: string) => {
    setEditingComment(commentId);
    setEditCommentText(currentContent);
  };

  const handleCancelEdit = () => {
    setEditingComment(null);
    setEditCommentText("");
  };

  const handleUpdateComment = async (filmId: number, commentId: number) => {
    const content = editCommentText.trim();
    if (!content) return;

    try {
      setCommentLoading(commentId);
      await socialService.updateComment(commentId, content);
      await refreshInteractions(filmId);
      setEditingComment(null);
      setEditCommentText("");
      toast.success("Yorum güncellendi");
    } catch {
      toast.error("Yorum güncellenemedi");
    } finally {
      setCommentLoading(null);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-white text-xl">Yükleniyor...</div>
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[50vh] gap-4 text-center">
        <p className="text-red-400 text-lg">{loadError}</p>
        <button
          onClick={() => {
            setLoading(true);
            loadInitialData();
          }}
          className="px-6 py-2.5 bg-purple-500 hover:bg-purple-600 text-white rounded-xl transition-colors"
        >
          Tekrar Dene
        </button>
      </div>
    );
  }

  const displayName = currentUser?.display_name || currentUser?.username || "Kullanıcı";
  const emptyFeedMessage =
    feedSource === "me"
      ? "Henüz bir aktiviten yok. Keşfet sayfasından izlediğin filmleri eklemeye başla!"
      : feedSource === "friends"
      ? "Arkadaşlarından henüz aktivite yok. Yeni arkadaşlar ekleyebilirsin!"
      : "Henüz aktivite yok. Film izleyerek veya arkadaş ekleyerek başla!";

  return (
    <div className="space-y-4 sm:space-y-6 pb-20 overflow-x-hidden">
      {/* Welcome Section */}
      <div className="relative bg-gradient-to-r from-purple-900/40 to-pink-900/40 rounded-2xl p-4 sm:p-6 border border-purple-500/20 overflow-hidden">
        <div className="absolute inset-0 opacity-10 blur-sm">
          <div className="absolute inset-0 grid grid-cols-3 gap-2 p-2">
            <img
              src="https://images.unsplash.com/photo-1753944847480-92f369a5f00e?crop=entropy&cs=tinysrgb&fit=max&fm=jpg&q=80&w=1080"
              alt=""
              className="w-full h-full object-cover rounded"
            />
            <img
              src="https://images.unsplash.com/photo-1764689668473-b834a1a575e7?crop=entropy&cs=tinysrgb&fit=max&fm=jpg&q=80&w=1080"
              alt=""
              className="w-full h-full object-cover rounded"
            />
            <img
              src="https://images.unsplash.com/photo-1620146095812-813e2de733b1?crop=entropy&cs=tinysrgb&fit=max&fm=jpg&q=80&w=1080"
              alt=""
              className="w-full h-full object-cover rounded"
            />
          </div>
        </div>
        <div className="relative z-10">
          <h1 className="text-2xl sm:text-3xl text-white mb-2">
            Merhaba, {displayName}! 👋
          </h1>
          <p className="text-gray-300 text-sm sm:text-base">
            Bu hafta {weeklyMovies} içerik izledin.{" "}
            {weeklyMovies > 0 ? "Harika gidiyorsun!" : "Haydi izlediklerini kaydetmeye başla!"}
          </p>
        </div>
      </div>

      {/* Stats Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 border border-purple-500/10">
          <div className="text-3xl mb-2 text-purple-400">{stats.total_movies}</div>
          <div className="text-gray-400 text-sm">Film</div>
        </div>
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 border border-purple-500/10">
          <div className="text-3xl mb-2 text-pink-400">
            {stats.total_series + (stats.total_animes || 0)}
          </div>
          <div className="text-gray-400 text-sm">Dizi / Anime</div>
        </div>
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 border border-purple-500/10">
          <div className="text-3xl mb-2 text-blue-400">{stats.total_reviews}</div>
          <div className="text-gray-400 text-sm">Yorumlarım</div>
        </div>
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 border border-purple-500/10">
          <div className="text-3xl mb-2 text-green-400">{stats.total_followers}</div>
          <div className="text-gray-400 text-sm">Arkadaş</div>
        </div>
      </div>

      {/* Badges */}
      <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 sm:p-6 border border-purple-500/10">
        <h2 className="text-lg sm:text-xl text-white mb-4">Rozetlerim</h2>
        {stats.badges && stats.badges.length > 0 ? (
          <div className="flex flex-wrap gap-3">
            {stats.badges.map((badge, index) => (
              <div
                key={index}
                className={`px-4 py-2.5 rounded-lg border transition-transform hover:scale-105 ${getBadgeStyle(badge.rarity)}`}
              >
                {badge.name}
              </div>
            ))}
          </div>
        ) : (
          <p className="text-gray-400">
            Henüz rozet kazanmadın. Film izleyerek ve yorum yazarak rozet kazanabilirsin!
          </p>
        )}
      </div>

      {/* Personalized Recommendations */}
      {recommendations.length > 0 && (
        <div className="bg-slate-900/50 backdrop-blur rounded-xl p-4 sm:p-6 border border-purple-500/10">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg sm:text-xl text-white flex items-center gap-2">
              <Sparkles className="w-5 h-5 text-purple-400" />
              Sana Özel Öneriler
            </h2>
            <Link
              to="/discover"
              className="text-xs sm:text-sm text-purple-400 hover:text-purple-300 transition-colors"
            >
              Tümünü Keşfet →
            </Link>
          </div>
          <div className="flex gap-3 overflow-x-auto pb-2 scrollbar-thin scrollbar-thumb-slate-700 scrollbar-track-transparent">
            {recommendations.map((movie) => (
              <Link
                key={movie.id}
                to={`/movie/${movie.id}`}
                className="flex-shrink-0 w-28 sm:w-32 group"
              >
                <div className="relative aspect-[2/3] rounded-lg overflow-hidden bg-slate-800/50 border border-purple-500/10 group-hover:border-purple-500/40 transition-all">
                  <img
                    src={resolvePosterUrl(movie.poster_path)}
                    alt={movie.title}
                    loading="lazy"
                    className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                  />
                  {movie.vote_average ? (
                    <div className="absolute top-1.5 right-1.5 bg-black/80 px-1.5 py-0.5 rounded flex items-center gap-0.5">
                      <Star className="w-3 h-3 text-yellow-400 fill-yellow-400" />
                      <span className="text-[11px] text-yellow-400 font-semibold">
                        {movie.vote_average.toFixed(1)}
                      </span>
                    </div>
                  ) : null}
                </div>
                <p className="text-white text-xs sm:text-sm mt-1.5 line-clamp-1 group-hover:text-purple-400 transition-colors">
                  {movie.title}
                </p>
              </Link>
            ))}
          </div>
        </div>
      )}

      {/* Activity Feed */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h2 className="text-xl sm:text-2xl text-white">Aktiviteler</h2>
          <div className="flex bg-slate-900/70 rounded-lg p-1 gap-0.5 sm:gap-1">
            <button
              onClick={() => setFeedSource("all")}
              className={`px-2.5 sm:px-4 py-1.5 sm:py-2 rounded-md text-xs sm:text-sm font-medium transition-all flex items-center gap-1 sm:gap-2 ${
                feedSource === "all"
                  ? "bg-purple-500/30 text-purple-300 border border-purple-500/30"
                  : "text-gray-400 hover:text-white hover:bg-slate-700/50"
              }`}
            >
              <Globe className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
              <span>Hepsi</span>
            </button>
            <button
              onClick={() => setFeedSource("friends")}
              className={`px-2.5 sm:px-4 py-1.5 sm:py-2 rounded-md text-xs sm:text-sm font-medium transition-all flex items-center gap-1 sm:gap-2 ${
                feedSource === "friends"
                  ? "bg-purple-500/30 text-purple-300 border border-purple-500/30"
                  : "text-gray-400 hover:text-white hover:bg-slate-700/50"
              }`}
            >
              <Users className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
              <span>Arkadaşlar</span>
            </button>
            <button
              onClick={() => setFeedSource("me")}
              className={`px-2.5 sm:px-4 py-1.5 sm:py-2 rounded-md text-xs sm:text-sm font-medium transition-all flex items-center gap-1 sm:gap-2 ${
                feedSource === "me"
                  ? "bg-purple-500/30 text-purple-300 border border-purple-500/30"
                  : "text-gray-400 hover:text-white hover:bg-slate-700/50"
              }`}
            >
              <UserIcon className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
              <span>Ben</span>
            </button>
          </div>
        </div>

        {feedLoading ? (
          <div className="bg-slate-900/50 backdrop-blur rounded-xl p-8 border border-purple-500/10 text-center">
            <p className="text-gray-400">Yükleniyor...</p>
          </div>
        ) : feed.length === 0 ? (
          <div className="bg-slate-900/50 backdrop-blur rounded-xl p-8 border border-purple-500/10 text-center">
            <p className="text-gray-400">{emptyFeedMessage}</p>
          </div>
        ) : (
          feed.map((item) => {
            const movieDate = parseUtcDate(item.film.izlenme_tarihi);
            const posterUrl = resolvePosterUrl(item.film.poster_path);
            const detailPath = getDetailPath(item.film);
            const activityVerb = getActivityVerb(item.activity_type);
            const interaction = interactions[item.film.id];

            return (
              <div
                key={`${item.user.id}-${item.film.id}`}
                className="bg-slate-900/50 backdrop-blur rounded-xl p-4 border border-purple-500/10 hover:border-purple-500/30 transition-all"
              >
                <div className="flex gap-4">
                  {/* User Avatar */}
                  <Link to={`/profile/${item.user.id}`} className="flex-shrink-0">
                    {item.user.picture ? (
                      <img
                        src={item.user.picture}
                        alt={item.user.username}
                        className="w-12 h-12 rounded-full object-cover ring-2 ring-purple-500/30"
                      />
                    ) : (
                      <div className="w-12 h-12 rounded-full bg-gradient-to-br from-purple-500 to-pink-500 flex items-center justify-center text-white font-bold ring-2 ring-purple-500/30">
                        {item.user.username.charAt(0).toUpperCase()}
                      </div>
                    )}
                  </Link>

                  <div className="flex-1 min-w-0">
                    {/* Activity Header */}
                    <div className="flex items-center gap-2 mb-2 flex-wrap">
                      <Link
                        to={`/profile/${item.user.id}`}
                        className="text-white hover:text-purple-400 transition-colors font-medium"
                      >
                        {item.user.display_name || item.user.username}
                      </Link>
                      <span className="text-gray-500">{activityVerb}</span>
                      <span className="text-gray-500 text-xs sm:text-sm ml-auto">
                        {formatDistanceToNow(movieDate, {
                          addSuffix: true,
                          locale: tr,
                        })}
                      </span>
                    </div>

                    {/* Media Info */}
                    <div className="flex gap-3">
                      <Link to={detailPath} className="flex-shrink-0">
                        <img
                          src={posterUrl}
                          alt={item.film.title}
                          className="w-16 h-24 object-cover rounded-lg"
                        />
                      </Link>
                      <div className="flex-1 min-w-0">
                        <Link
                          to={detailPath}
                          className="text-white hover:text-purple-400 transition-colors font-medium block truncate"
                        >
                          {item.film.title}
                        </Link>
                        {item.film.release_date && (
                          <div className="text-gray-400 text-sm">
                            {new Date(item.film.release_date).getFullYear()}
                          </div>
                        )}
                        {item.film.kisisel_puan != null && (
                          <div className="flex items-center gap-1 mt-1">
                            <Star className="w-4 h-4 text-yellow-400 fill-yellow-400" />
                            <span className="text-yellow-400">{item.film.kisisel_puan}/10</span>
                          </div>
                        )}
                        {item.film.kisisel_yorum && (
                          <p className="text-gray-300 mt-2 text-sm line-clamp-2">
                            "{item.film.kisisel_yorum}"
                          </p>
                        )}
                      </div>
                    </div>

                    {/* Actions */}
                    <div className="flex items-center gap-4 mt-3 text-gray-400">
                      <button
                        type="button"
                        onClick={() => handleLike(item.film.id)}
                        disabled={likeLoading === item.film.id}
                        className={`flex items-center gap-2 transition-colors px-3 py-1.5 rounded-lg ${
                          interaction?.is_liked_by_me
                            ? "text-pink-400 bg-pink-500/10"
                            : "hover:text-pink-400 hover:bg-pink-500/10"
                        } disabled:opacity-50`}
                      >
                        <Heart
                          className={`w-5 h-5 ${interaction?.is_liked_by_me ? "fill-pink-400" : ""}`}
                        />
                        <span className="text-sm">{interaction?.like_count || 0}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleToggleComments(item.film.id)}
                        className={`flex items-center gap-2 transition-colors px-3 py-1.5 rounded-lg ${
                          showComments === item.film.id
                            ? "text-blue-400 bg-blue-500/10"
                            : "hover:text-blue-400 hover:bg-blue-500/10"
                        }`}
                      >
                        <MessageCircle className="w-5 h-5" />
                        <span className="text-sm">{interaction?.comment_count || 0}</span>
                      </button>
                    </div>

                    {/* Comments Section */}
                    {showComments === item.film.id && (
                      <div className="mt-4 space-y-3 border-t border-slate-700/50 pt-4">
                        <div className="flex gap-2">
                          <input
                            type="text"
                            value={commentInput[item.film.id] || ""}
                            onChange={(e) =>
                              setCommentInput((prev) => ({
                                ...prev,
                                [item.film.id]: e.target.value,
                              }))
                            }
                            placeholder="Yorum yaz..."
                            className="flex-1 min-w-0 bg-slate-800/50 border border-slate-700 rounded-lg px-4 py-2 text-white placeholder-gray-500 focus:outline-none focus:border-purple-500"
                            onKeyDown={(e) => {
                              if (e.key === "Enter") {
                                handleAddComment(item.film.id);
                              }
                            }}
                          />
                          <button
                            type="button"
                            onClick={() => handleAddComment(item.film.id)}
                            disabled={
                              commentLoading === item.film.id ||
                              !commentInput[item.film.id]?.trim()
                            }
                            className="px-4 py-2 bg-purple-500 hover:bg-purple-600 text-white rounded-lg transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex-shrink-0"
                          >
                            <Send className="w-5 h-5" />
                          </button>
                        </div>

                        {interaction?.comments?.map((comment) => (
                          <div
                            key={comment.id}
                            className="flex gap-3 p-3 bg-slate-800/30 rounded-lg"
                          >
                            <Link to={`/profile/${comment.user.id}`} className="flex-shrink-0">
                              {comment.user.picture ? (
                                <img
                                  src={comment.user.picture}
                                  alt={comment.user.username}
                                  className="w-8 h-8 rounded-full object-cover"
                                />
                              ) : (
                                <div className="w-8 h-8 rounded-full bg-gradient-to-br from-purple-500 to-pink-500 flex items-center justify-center text-white text-sm font-bold">
                                  {comment.user.username.charAt(0).toUpperCase()}
                                </div>
                              )}
                            </Link>
                            <div className="flex-1 min-w-0">
                              <div className="flex items-center gap-2">
                                <Link
                                  to={`/profile/${comment.user.id}`}
                                  className="text-white text-sm font-medium hover:text-purple-400 truncate"
                                >
                                  {comment.user.display_name || comment.user.username}
                                </Link>
                                <span className="text-gray-500 text-xs flex-shrink-0">
                                  {formatDistanceToNow(parseUtcDate(comment.created_at), {
                                    addSuffix: true,
                                    locale: tr,
                                  })}
                                </span>
                                {String(currentUser?.id) === String(comment.user_id) && (
                                  <div className="ml-auto flex items-center gap-1 flex-shrink-0">
                                    {editingComment === comment.id ? (
                                      <>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            handleUpdateComment(item.film.id, comment.id)
                                          }
                                          disabled={
                                            commentLoading === comment.id ||
                                            !editCommentText.trim()
                                          }
                                          className="text-green-400 hover:text-green-300 transition-colors disabled:opacity-50"
                                        >
                                          <Check className="w-4 h-4" />
                                        </button>
                                        <button
                                          type="button"
                                          onClick={handleCancelEdit}
                                          className="text-gray-500 hover:text-gray-300 transition-colors"
                                        >
                                          <X className="w-4 h-4" />
                                        </button>
                                      </>
                                    ) : (
                                      <>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            handleStartEditComment(comment.id, comment.content)
                                          }
                                          className="text-gray-500 hover:text-blue-400 transition-colors"
                                        >
                                          <Pencil className="w-4 h-4" />
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            handleDeleteComment(item.film.id, comment.id)
                                          }
                                          className="text-gray-500 hover:text-red-400 transition-colors"
                                        >
                                          <X className="w-4 h-4" />
                                        </button>
                                      </>
                                    )}
                                  </div>
                                )}
                              </div>
                              {editingComment === comment.id ? (
                                <input
                                  type="text"
                                  value={editCommentText}
                                  onChange={(e) => setEditCommentText(e.target.value)}
                                  className="w-full mt-1 bg-slate-700/50 border border-slate-600 rounded px-2 py-1 text-gray-300 text-sm focus:outline-none focus:border-purple-500"
                                  onKeyDown={(e) => {
                                    if (e.key === "Enter") {
                                      handleUpdateComment(item.film.id, comment.id);
                                    } else if (e.key === "Escape") {
                                      handleCancelEdit();
                                    }
                                  }}
                                  autoFocus
                                />
                              ) : (
                                <p className="text-gray-300 text-sm mt-1 break-words">
                                  {comment.content}
                                </p>
                              )}
                            </div>
                          </div>
                        ))}

                        {interaction?.commentsLoaded && interaction.comments.length === 0 && (
                          <p className="text-gray-500 text-sm text-center py-2">Henüz yorum yok</p>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Quick Add Button */}
      <Link
        to="/discover"
        title="İçerik Keşfet"
        className="fixed bottom-20 md:bottom-6 right-6 z-40 w-12 h-12 sm:w-14 sm:h-14 bg-gradient-to-br from-purple-500 to-pink-500 rounded-full flex items-center justify-center shadow-lg hover:shadow-purple-500/50 transition-all hover:scale-110 text-white"
      >
        <span className="text-2xl leading-none">+</span>
      </Link>
    </div>
  );
}
