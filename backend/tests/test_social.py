"""Offline social router tests (friends, compatibility, feed, likes, comments)."""


def test_cannot_send_friend_request_to_self(client, create_user, auth_headers):
    """Regresyon testi (str vs int): Kullanıcı kendine arkadaşlık isteği gönderdiğinde 400 almalıdır."""
    alice = create_user(username="alice", email="alice@example.com")

    resp = client.post(
        "/api/social/friends/request",
        json={"friend_id": alice.id},
        headers=auth_headers(alice),
    )
    assert resp.status_code == 400
    assert "kendinize" in resp.json()["detail"].lower()


def test_friend_request_accept_mutual_reject_and_unfriend(client, create_user, auth_headers):
    """Arkadaşlık isteği gönderme, reddetme, yeniden gönderme, çift yönlü kabul ve çıkarma akışı."""
    alice = create_user(username="alice", email="alice@example.com")
    bob = create_user(username="bob", email="bob@example.com")

    # Alice -> Bob istek gönderir
    req_resp = client.post(
        "/api/social/friends/request",
        json={"friend_id": bob.id},
        headers=auth_headers(alice),
    )
    assert req_resp.status_code == 200
    friendship_id = req_resp.json()["id"]
    assert req_resp.json()["status"] == "pending"

    # Bob gelen istekleri listeler (eager-loaded user dahil)
    incoming = client.get("/api/social/friends/requests", headers=auth_headers(bob))
    assert incoming.status_code == 200
    assert len(incoming.json()) == 1
    assert incoming.json()[0]["user"]["username"] == "alice"

    # Bob reddeder (kayıt silinir, tekrar istek gönderilebilir)
    reject_resp = client.put(
        f"/api/social/friends/requests/{friendship_id}",
        json={"status": "rejected"},
        headers=auth_headers(bob),
    )
    assert reject_resp.status_code == 200

    # Alice tekrar istek gönderir
    req_resp2 = client.post(
        "/api/social/friends/request",
        json={"friend_id": bob.id},
        headers=auth_headers(alice),
    )
    assert req_resp2.status_code == 200
    friendship_id2 = req_resp2.json()["id"]

    # Bob kabul eder -> çift yönlü (mutual) arkadaşlık oluşur
    accept_resp = client.put(
        f"/api/social/friends/requests/{friendship_id2}",
        json={"status": "accepted"},
        headers=auth_headers(bob),
    )
    assert accept_resp.status_code == 200
    assert accept_resp.json()["status"] == "accepted"

    # Her iki taraf için de isFriend=True olmalı
    status_alice = client.get(
        f"/api/social/friends/status/{bob.id}",
        headers=auth_headers(alice),
    )
    assert status_alice.status_code == 200
    assert status_alice.json() == {
        "isFollowing": True,
        "isFollower": True,
        "isFriend": True,
        "hasPendingSent": False,
        "hasPendingReceived": False,
        "pendingRequestId": None,
    }

    status_bob = client.get(
        f"/api/social/friends/status/{alice.id}",
        headers=auth_headers(bob),
    )
    assert status_bob.status_code == 200
    assert status_bob.json()["isFriend"] is True

    # Arkadaş listesinde görünmeli
    friends_alice = client.get("/api/social/friends", headers=auth_headers(alice))
    assert friends_alice.status_code == 200
    assert [u["id"] for u in friends_alice.json()] == [bob.id]

    # Arkadaşlıktan çıkarma (her iki yönü de siler)
    unfriend = client.delete(
        f"/api/social/friends/{bob.id}",
        headers=auth_headers(alice),
    )
    assert unfriend.status_code == 200

    status_after = client.get(
        f"/api/social/friends/status/{alice.id}",
        headers=auth_headers(bob),
    )
    assert status_after.json()["isFriend"] is False
    assert status_after.json()["isFollowing"] is False


def test_compatibility_score_zero_and_common_films(client, create_user, create_film, auth_headers):
    """Uyum skoru: 0 filmde 0.0, ortak filmlerde doğru Jaccard yüzdesi dönmelidir."""
    alice = create_user(username="alice", email="alice@example.com")
    bob = create_user(username="bob", email="bob@example.com")

    # 0 film durumu
    zero_resp = client.get(
        f"/api/social/compatibility/{bob.id}",
        headers=auth_headers(alice),
    )
    assert zero_resp.status_code == 200
    assert zero_resp.json() == {
        "user1_id": alice.id,
        "user2_id": bob.id,
        "common_films": 0,
        "user1_total_films": 0,
        "user2_total_films": 0,
        "compatibility_percentage": 0.0,
    }

    # Alice: {100, 200}, Bob: {200, 300} -> 1 ortak / 3 benzersiz = 33.33%
    create_film(alice, tmdb_id=100, title="Movie A")
    create_film(alice, tmdb_id=200, title="Movie B")
    create_film(bob, tmdb_id=200, title="Movie B")
    create_film(bob, tmdb_id=300, title="Movie C")

    score_resp = client.get(
        f"/api/social/compatibility/{bob.id}",
        headers=auth_headers(alice),
    )
    assert score_resp.status_code == 200
    assert score_resp.json() == {
        "user1_id": alice.id,
        "user2_id": bob.id,
        "common_films": 1,
        "user1_total_films": 2,
        "user2_total_films": 2,
        "compatibility_percentage": 33.33,
    }


def test_social_feed_all_friends_and_me(client, create_user, create_film, auth_headers):
    """Sosyal akış 'all', 'friends' ve 'me' filtrelerine göre doğru öğeleri döndürmelidir."""
    alice = create_user(username="alice", email="alice@example.com")
    bob = create_user(username="bob", email="bob@example.com")
    charlie = create_user(username="charlie", email="charlie@example.com")

    # Alice ve Bob arkadaş olur (Charlie arkadaş değil)
    req = client.post(
        "/api/social/friends/request",
        json={"friend_id": bob.id},
        headers=auth_headers(alice),
    )
    client.put(
        f"/api/social/friends/requests/{req.json()['id']}",
        json={"status": "accepted"},
        headers=auth_headers(bob),
    )

    create_film(alice, tmdb_id=10, title="Alice Movie")
    create_film(bob, tmdb_id=20, title="Bob Movie")
    create_film(charlie, tmdb_id=30, title="Charlie Movie")

    feed_me = client.get("/api/social/feed?source=me", headers=auth_headers(alice))
    assert feed_me.status_code == 200
    assert [item["film"]["title"] for item in feed_me.json()] == ["Alice Movie"]

    feed_friends = client.get("/api/social/feed?source=friends", headers=auth_headers(alice))
    assert feed_friends.status_code == 200
    assert [item["film"]["title"] for item in feed_friends.json()] == ["Bob Movie"]

    feed_all = client.get("/api/social/feed?source=all", headers=auth_headers(alice))
    assert feed_all.status_code == 200
    titles_all = {item["film"]["title"] for item in feed_all.json()}
    assert titles_all == {"Alice Movie", "Bob Movie"}
    assert "Charlie Movie" not in titles_all


def test_activity_likes_unlike_and_duplicate_like(client, create_user, create_film, auth_headers):
    """Aktivite beğenme, çift beğeni reddi (400), interactions özeti ve beğeni kaldırma."""
    alice = create_user(username="alice", email="alice@example.com")
    bob = create_user(username="bob", email="bob@example.com")
    film = create_film(alice, tmdb_id=550, title="Fight Club")

    # Bob beğenir
    like_resp = client.post(
        f"/api/social/activity/{film.id}/like",
        headers=auth_headers(bob),
    )
    assert like_resp.status_code == 200
    assert "like_id" in like_resp.json()

    # Çift beğeni -> 400
    dup_resp = client.post(
        f"/api/social/activity/{film.id}/like",
        headers=auth_headers(bob),
    )
    assert dup_resp.status_code == 400

    # Interactions kontrolü (Bob için is_liked_by_me=True, Alice için False)
    inter_bob = client.get(
        f"/api/social/activity/{film.id}/interactions",
        headers=auth_headers(bob),
    )
    assert inter_bob.status_code == 200
    assert inter_bob.json()["like_count"] == 1
    assert inter_bob.json()["is_liked_by_me"] is True
    assert "password_hash" not in inter_bob.json()["likes"][0]["user"]

    inter_alice = client.get(
        f"/api/social/activity/{film.id}/interactions",
        headers=auth_headers(alice),
    )
    assert inter_alice.status_code == 200
    assert inter_alice.json()["is_liked_by_me"] is False

    # Beğeniyi kaldır
    unlike_resp = client.delete(
        f"/api/social/activity/{film.id}/like",
        headers=auth_headers(bob),
    )
    assert unlike_resp.status_code == 200

    inter_after = client.get(
        f"/api/social/activity/{film.id}/interactions",
        headers=auth_headers(bob),
    )
    assert inter_after.json()["like_count"] == 0
    assert inter_after.json()["is_liked_by_me"] is False


def test_comment_crud_ownership_and_blank_validation(client, create_user, create_film, auth_headers):
    """Regresyon testi (42 != '42'): Sahibi yorumunu güncelleyip silebilmeli, başkası 403 almalı, boş yorum reddedilmelidir."""
    alice = create_user(username="alice", email="alice@example.com")
    bob = create_user(username="bob", email="bob@example.com")
    film = create_film(alice, tmdb_id=680, title="Pulp Fiction")

    # Boş / sadece boşluk içeren yorum reddi -> 400
    blank_resp = client.post(
        f"/api/social/activity/{film.id}/comment",
        json={"film_id": film.id, "content": "    \t\n  "},
        headers=auth_headers(bob),
    )
    assert blank_resp.status_code == 400

    # Bob geçerli yorum ekler
    create_resp = client.post(
        f"/api/social/activity/{film.id}/comment",
        json={"film_id": film.id, "content": "  Müthiş senaryo!  "},
        headers=auth_headers(bob),
    )
    assert create_resp.status_code == 200
    comment_id = create_resp.json()["id"]
    assert create_resp.json()["content"] == "Müthiş senaryo!"
    assert create_resp.json()["user_id"] == bob.id

    # Boş güncelleme reddi -> 400
    blank_upd = client.put(
        f"/api/social/activity/comment/{comment_id}",
        json={"content": "   "},
        headers=auth_headers(bob),
    )
    assert blank_upd.status_code == 400

    # Alice (başka kullanıcı) düzenleyemez ve silemez -> 403
    forbid_upd = client.put(
        f"/api/social/activity/comment/{comment_id}",
        json={"content": "Yetkisiz düzenleme"},
        headers=auth_headers(alice),
    )
    assert forbid_upd.status_code == 403

    forbid_del = client.delete(
        f"/api/social/activity/comment/{comment_id}",
        headers=auth_headers(alice),
    )
    assert forbid_del.status_code == 403

    # Bob (yorum sahibi) kendi yorumunu güncelleyebilir -> 200
    own_upd = client.put(
        f"/api/social/activity/comment/{comment_id}",
        json={"content": "Güncellenmiş harika yorum!"},
        headers=auth_headers(bob),
    )
    assert own_upd.status_code == 200
    assert own_upd.json()["content"] == "Güncellenmiş harika yorum!"

    # Bob (yorum sahibi) kendi yorumunu silebilir -> 200
    own_del = client.delete(
        f"/api/social/activity/comment/{comment_id}",
        headers=auth_headers(bob),
    )
    assert own_del.status_code == 200
    assert own_del.json()["message"] == "Yorum silindi"
