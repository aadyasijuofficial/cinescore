# CineScore – Movie reviews with automatic star ratings (DistilBERT)

Users write a review; a fine-tuned DistilBERT model predicts sentiment, which is converted
into an estimated 1-5 star rating. Movie ratings are the average of all stored review ratings.

## Setup
1. Download `distilbert-final.zip` from this repository's Releases section and unzip it into this folder so `distilbert-final/config.json` exists.
2. `pip install -r requirements.txt`
3. `python app.py` then open http://127.0.0.1:5000

Optional: for new movie listings, put your own free TMDB API key in `tmdb_key.txt`.

## How stars are estimated
The model is binary (negative/positive). With P = probability of positive:
`stars = round(1 + 4 * P)` (P=0.5 -> 3 stars, P near 1 -> 5, P near 0 -> 1).
Reviews with top probability < 0.60 are labelled "Mixed". These stars are an approximation,
not a directly trained 5-class prediction. For direct prediction, fine-tune on 1-5 star data.

## Structure
- `sentiment.py` model inference + star mapping  - `app.py` Flask routes + SQLite
- `templates/`, `static/` UI  - `reviews.db` created on first run (movies are seeded)
- Posters: set `movies.poster_url` to use real images; otherwise a generated poster is shown.
