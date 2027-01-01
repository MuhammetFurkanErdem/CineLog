import { useState, useEffect, useMemo, useCallback } from "react";
import { TrendingUp, Calendar, Clock, Film, Tv, Star, Loader2 } from "lucide-react";
import { movieService, userService, parseUtcDate } from "../../utils/api";

interface BackendFilm {
  id: number;
  media_type?: "movie" | "series" | "anime";
  izlendi: boolean;
  is_favorite: boolean;
  is_watchlist: boolean;
  kisisel_puan?: number | null;
  kisisel_yorum?: string | null;
  runtime_minutes?: number | null;
  izlenme_tarihi: string;
}

interface BackendStats {
  total_movies: number;
  total_series: number;
  total_animes?: number;
  average_rating: number | null;
  total_watch_hours: number;
  total_reviews: number;
  badges?: Array<{ name: string; rarity: "legendary" | "rare" | "common" }>;
}

interface GenreStat {
  name: string;
  count: number;
}

export function Stats() {
  const [loading, setLoading] = useState(true);
  const [backendStats, setBackendStats] = useState<BackendStats | null>(null);
  const [items, setItems] = useState<BackendFilm[]>([]);
  const [genres, setGenres] = useState<GenreStat[]>([]);

  const fetchStats = useCallback(async () => {
    try {
      const [statsRes, listRes, genresRes] = await Promise.all([
        userService.getUserStats(),
        movieService.getUserMovies(),
        movieService.getGenreStats().catch(() => ({ genres: [] })),
      ]);
      setBackendStats(statsRes);
      setItems(Array.isArray(listRes) ? listRes : []);
      setGenres(Array.isArray(genresRes?.genres) ? genresRes.genres : []);
    } catch {
      // Fallback handled by defaults
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStats();
    const onFocus = () => {
      if (document.visibilityState === "visible") fetchStats();
    };
    document.addEventListener("visibilitychange", onFocus);
    return () => document.removeEventListener("visibilitychange", onFocus);
  }, [fetchStats]);

  const derived = useMemo(() => {
    const totalMovies = backendStats?.total_movies ?? 0;
    const totalSeries = backendStats?.total_series ?? 0;
    const totalAnimes = backendStats?.total_animes ?? 0;
    const totalHours = backendStats?.total_watch_hours ?? 0;
    const avgRating = backendStats?.average_rating ?? 0;
    const totalFavorites = items.filter((i) => i.is_favorite).length;
    const totalWatchlist = items.filter((i) => i.is_watchlist).length;

    const months = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
    const currentYear = new Date().getFullYear();

    const monthlyData = months.map((month, index) => {
      const inMonth = items.filter((item) => {
        if (!item.izlendi) return false;
        const date = parseUtcDate(item.izlenme_tarihi);
        return date.getFullYear() === currentYear && date.getMonth() === index;
      });
      const movies = inMonth.filter((i) => (i.media_type || "movie") === "movie").length;
      const series = inMonth.filter(
        (i) => i.media_type === "series" || i.media_type === "anime"
      ).length;
      return { month, movies, series };
    });

    const oneWeekAgo = new Date();
    oneWeekAgo.setDate(oneWeekAgo.getDate() - 7);
    const inWeek = items.filter((item) => parseUtcDate(item.izlenme_tarihi) >= oneWeekAgo);
    const weekWatched = inWeek.filter((item) => item.izlendi);
    const weekMovies = weekWatched.filter((i) => (i.media_type || "movie") === "movie").length;
    const weekSeries = weekWatched.filter(
      (i) => i.media_type === "series" || i.media_type === "anime"
    ).length;
    const weekMinutes = weekWatched.reduce((sum, i) => {
      if (i.runtime_minutes) return sum + i.runtime_minutes;
      if (i.media_type === "series") return sum + 45;
      if (i.media_type === "anime") return sum + 24;
      return sum + 120;
    }, 0);
    const weekReviews = inWeek.filter(
      (i) => i.kisisel_yorum && i.kisisel_yorum.trim().length > 0
    ).length;

    return {
      totalMovies,
      totalSeries,
      totalAnimes,
      totalHours,
      avgRating,
      totalFavorites,
      totalWatchlist,
      monthlyData,
      thisWeek: {
        movies: weekMovies,
        series: weekSeries,
        hours: Math.round(weekMinutes / 60),
        reviews: weekReviews,
      },
    };
  }, [backendStats, items]);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <Loader2 className="w-8 h-8 text-purple-500 animate-spin" />
        <span className="ml-3 text-gray-400">İstatistikler yükleniyor...</span>
      </div>
    );
  }

  const maxMonthly = Math.max(
    ...derived.monthlyData.map((d) => Math.max(d.movies, d.series)),
    1
  );
  const maxGenreCount = Math.max(...genres.map((g) => g.count), 1);
  const badges = backendStats?.badges || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-3xl text-white mb-2">İstatistiklerim</h1>
        <p className="text-gray-400">İzleme alışkanlıklarını keşfet</p>
      </div>

      {/* Overview Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-gradient-to-br from-purple-900/40 to-purple-900/20 rounded-xl p-6 border border-purple-500/20">
          <Film className="w-8 h-8 text-purple-400 mb-3" />
          <div className="text-3xl text-white mb-1">{derived.totalMovies}</div>
          <div className="text-gray-400">Toplam Film</div>
        </div>

        <div className="bg-gradient-to-br from-pink-900/40 to-pink-900/20 rounded-xl p-6 border border-pink-500/20">
          <Tv className="w-8 h-8 text-pink-400 mb-3" />
          <div className="text-3xl text-white mb-1">
            {derived.totalSeries + derived.totalAnimes}
          </div>
          <div className="text-gray-400">Toplam Dizi/Anime</div>
        </div>

        <div className="bg-gradient-to-br from-blue-900/40 to-blue-900/20 rounded-xl p-6 border border-blue-500/20">
          <Clock className="w-8 h-8 text-blue-400 mb-3" />
          <div className="text-3xl text-white mb-1">
            {derived.totalHours.toLocaleString()}
          </div>
          <div className="text-gray-400">Saat İzlendi</div>
        </div>

        <div className="bg-gradient-to-br from-yellow-900/40 to-yellow-900/20 rounded-xl p-6 border border-yellow-500/20">
          <Star className="w-8 h-8 text-yellow-400 mb-3" />
          <div className="text-3xl text-white mb-1">{derived.avgRating.toFixed(1)}</div>
          <div className="text-gray-400">Ortalama Puanım</div>
        </div>
      </div>

      {/* Monthly Chart */}
      <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
        <div className="flex items-center gap-2 mb-6">
          <TrendingUp className="w-6 h-6 text-purple-400" />
          <h2 className="text-2xl text-white">
            Aylık İzleme Trendi ({new Date().getFullYear()})
          </h2>
        </div>

        <div className="flex gap-6 mb-6">
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 bg-purple-500 rounded"></div>
            <span className="text-gray-300">Filmler</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 bg-pink-500 rounded"></div>
            <span className="text-gray-300">Dizi / Anime</span>
          </div>
        </div>

        {/* Chart (h-full on columns ensures percentage bar heights render visibly!) */}
        <div className="flex items-stretch justify-between gap-2 h-64">
          {derived.monthlyData.map((data, index) => {
            const movieHeight = data.movies > 0 ? Math.max((data.movies / maxMonthly) * 100, 12) : 0;
            const seriesHeight = data.series > 0 ? Math.max((data.series / maxMonthly) * 100, 12) : 0;

            return (
              <div key={index} className="flex-1 h-full flex flex-col items-center">
                <div className="w-full flex-1 flex items-end justify-center gap-1 mb-2 border-b border-slate-800/80 pb-0.5">
                  <div
                    className="bg-purple-500 rounded-t hover:bg-purple-400 transition-all w-1/2"
                    style={{ height: `${movieHeight}%` }}
                    title={`${data.month}: ${data.movies} film`}
                  />
                  <div
                    className="bg-pink-500 rounded-t hover:bg-pink-400 transition-all w-1/2"
                    style={{ height: `${seriesHeight}%` }}
                    title={`${data.month}: ${data.series} dizi/anime`}
                  />
                </div>
                <div className="text-gray-400 text-xs sm:text-sm">{data.month}</div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Top Genres */}
      <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
        <h2 className="text-2xl text-white mb-6">En Çok İzlenen Türler</h2>
        {genres.length > 0 ? (
          <div className="space-y-4">
            {genres.map((genre) => {
              const pct = Math.round((genre.count / maxGenreCount) * 100);
              return (
                <div key={genre.name} className="space-y-1.5">
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-200 font-medium">{genre.name}</span>
                    <span className="text-purple-400">{genre.count} içerik</span>
                  </div>
                  <div className="w-full h-2.5 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-purple-500 to-pink-500 rounded-full transition-all duration-500"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="text-center py-8">
            <div className="text-4xl mb-4">🎭</div>
            <p className="text-gray-400">
              İzlediğin içeriklere göre tür dağılımın burada otomatik görünecek
            </p>
          </div>
        )}
      </div>

      {/* This Week Stats */}
      <div className="bg-gradient-to-r from-purple-900/40 to-pink-900/40 rounded-xl p-6 border border-purple-500/20">
        <div className="flex items-center gap-2 mb-6">
          <Calendar className="w-6 h-6 text-purple-400" />
          <h2 className="text-2xl text-white">Bu Hafta</h2>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="text-center">
            <div className="text-4xl text-white mb-2">{derived.thisWeek.movies}</div>
            <div className="text-gray-400">Film İzlendi</div>
          </div>
          <div className="text-center">
            <div className="text-4xl text-white mb-2">{derived.thisWeek.series}</div>
            <div className="text-gray-400">Dizi/Anime</div>
          </div>
          <div className="text-center">
            <div className="text-4xl text-white mb-2">{derived.thisWeek.hours}</div>
            <div className="text-gray-400">Saat</div>
          </div>
          <div className="text-center">
            <div className="text-4xl text-white mb-2">{derived.thisWeek.reviews}</div>
            <div className="text-gray-400">İnceleme</div>
          </div>
        </div>
      </div>

      {/* Achievements */}
      <div className="bg-slate-900/50 backdrop-blur rounded-xl p-6 border border-purple-500/10">
        <h2 className="text-2xl text-white mb-6">Rozetler</h2>
        {badges.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {badges.map((badge, index) => {
              const badgeStyle =
                badge.rarity === "legendary"
                  ? "bg-gradient-to-br from-yellow-500/20 to-orange-500/20 border-yellow-500/30"
                  : badge.rarity === "rare"
                  ? "bg-gradient-to-br from-purple-500/20 to-pink-500/20 border-purple-500/30"
                  : "bg-gradient-to-br from-blue-500/20 to-cyan-500/20 border-blue-500/30";

              return (
                <div
                  key={index}
                  className={`p-4 rounded-xl border flex items-center gap-4 ${badgeStyle}`}
                >
                  <div className="text-4xl">{badge.name.split(" ")[0]}</div>
                  <div>
                    <div className="text-white">{badge.name.split(" ").slice(1).join(" ")}</div>
                    <div className="text-gray-400 text-sm capitalize">{badge.rarity}</div>
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="text-center py-8">
            <div className="text-4xl mb-4">🏆</div>
            <p className="text-gray-400">Henüz rozet kazanmadınız. İzlemeye devam edin!</p>
          </div>
        )}
      </div>

      {/* Fun Facts */}
      <div className="bg-gradient-to-r from-purple-900/40 to-pink-900/40 rounded-xl p-6 border border-purple-500/20">
        <h2 className="text-2xl text-white mb-4">Eğlenceli İstatistikler</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="bg-black/20 rounded-lg p-4">
            <div className="text-purple-400 mb-2">🍿 Toplam İçerik</div>
            <div className="text-white">
              {derived.totalMovies + derived.totalSeries + derived.totalAnimes} film, dizi ve anime
              izledin
            </div>
          </div>
          <div className="bg-black/20 rounded-lg p-4">
            <div className="text-pink-400 mb-2">⏰ Zaman</div>
            <div className="text-white">
              {Math.floor(derived.totalHours / 24)} gün sinemada geçirdin
            </div>
          </div>
          <div className="bg-black/20 rounded-lg p-4">
            <div className="text-blue-400 mb-2">❤️ Favoriler</div>
            <div className="text-white">{derived.totalFavorites} içerik favorilerine eklendi</div>
          </div>
          <div className="bg-black/20 rounded-lg p-4">
            <div className="text-green-400 mb-2">📋 İzleme Listesi</div>
            <div className="text-white">
              {derived.totalWatchlist} içerik izlemeyi bekliyor
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
