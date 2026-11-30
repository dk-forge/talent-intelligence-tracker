

def test_a_move_both_referees_approved_is_moved_and_a_split_one_stays_drifted():
    import link_check as L
    ok = L.classify(200, "https://economictimes.indiatimes.com/a/articleshow/1.cms",
                    "https://m.economictimes.com/a/articleshow/1.cms")
    assert ok[0] == "moved"
    split = L.classify(200, "https://www.example-new.com/x/n1",
                       "https://www.example-old.com/x/n1")
    assert split[0] == "drifted"
    assert L.classify(200, "https://www.elobservador.com/x/n1",
                      "https://www.elobservador.com.uy/x/n1")[0] == "moved"
    assert L.classify(200, "https://evil.example/a/articleshow/1.cms",
                      "https://m.economictimes.com/a/articleshow/1.cms")[0] == "drifted"
