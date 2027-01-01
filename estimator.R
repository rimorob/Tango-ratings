## Tango Ratings estimator
##
## Competitor-judged Jack & Jill: every competitor scores every partner.
## Model for one pool (e.g. followers scored by leaders):
##
##   score = group average + skill estimate + rater bias + noise
##
## Skill and rater bias are estimated jointly by modified median polish
## (Tukey's alternating row/column sweeps with Huber-weighted means in
## place of medians), Huber softening of freak scores (c = 1.345,
## sigma-hat = 1.4826 * MAD of residuals), and empirical-Bayes shrinkage
## lambda = sigma^2 / tau^2 estimated from the event's own scores by EM
## variance components, separately for skill and for bias.
##
## Port of the Python simulation code (sim_trim.py: est_huber_als,
## sim_eb_estimate.py: em_variance_components), which was calibrated by
## simulation from known truth: harsh raters, 9 dances, Spearman ~0.88,
## true best on podium ~91% (plain average 0.76 / 73%).

## ---- core estimator ---------------------------------------------------
## M: matrix, rows = raters, columns = dancers being scored, NA = no score.
## Returns list(skill = per-column estimate, bias = per-row estimate,
##              mu = group average). Ranking score = mu + skill.
est_huber_als <- function(M, lam_t = 1.3, lam_s = 0.3, c = 1.345,
                          outer = 8, damp = 0.5) {
  base <- mean(M, na.rm = TRUE)
  Mc <- M - base
  obs <- !is.na(M)
  target <- numeric(ncol(M)); sev <- numeric(nrow(M))
  ## plain ALS init (same sweeps, unit weights)
  for (it in 1:50) {
    r1 <- Mc - sev;            r1[!obs] <- 0
    nt <- colSums(r1) / (colSums(obs) + lam_t)
    r2 <- Mc - rep(nt, each = nrow(M)); r2[!obs] <- 0
    ns <- rowSums(r2) / (rowSums(obs) + lam_s); ns <- ns - mean(ns)
    target <- damp * nt + (1 - damp) * target
    sev    <- damp * ns + (1 - damp) * sev
  }
  for (o in 1:outer) {
    resid <- Mc - sev - rep(target, each = nrow(M))
    s <- 1.4826 * median(abs(resid[obs] - median(resid[obs]))) + 1e-9
    W <- matrix(pmin(1, c * s / pmax(abs(resid), 1e-9)), nrow(M), ncol(M)); W[!obs] <- 0
    t <- target; sv <- sev
    for (it in 1:30) {
      r1 <- Mc - sv;           r1[!obs] <- 0
      nt <- colSums(W * r1) / (colSums(W) + lam_t)
      r2 <- Mc - rep(nt, each = nrow(M)); r2[!obs] <- 0
      ns <- rowSums(W * r2) / (rowSums(W) + lam_s); ns <- ns - mean(ns)
      t  <- damp * nt + (1 - damp) * t
      sv <- damp * ns + (1 - damp) * sv
    }
    target <- t; sev <- sv
  }
  list(skill = target, bias = sev, mu = base)
}

## ---- empirical-Bayes lambdas ------------------------------------------
## EM variance components for the crossed random-effects model.
## Returns c(sigma2, tau2_skill, tau2_bias); lambda = sigma2 / tau2.
em_variance_components <- function(M, iters = 60) {
  idx <- which(!is.na(M), arr.ind = TRUE)
  ri <- idx[, 1]; ti <- idx[, 2]; y <- M[idx]
  n_r <- nrow(M); n_t <- ncol(M); N <- length(y)
  mu <- mean(y); tau2_t <- 0.45; tau2_s <- 1.0; sig2 <- 0.57
  ZtZ <- matrix(0, n_t + n_r, n_t + n_r)
  for (k in 1:N) {
    a <- ti[k]; b <- n_t + ri[k]
    ZtZ[a, a] <- ZtZ[a, a] + 1; ZtZ[b, b] <- ZtZ[b, b] + 1
    ZtZ[a, b] <- ZtZ[a, b] + 1; ZtZ[b, a] <- ZtZ[b, a] + 1
  }
  for (it in 1:iters) {
    P <- ZtZ / sig2
    diag(P)[1:n_t] <- diag(P)[1:n_t] + 1 / tau2_t
    diag(P)[n_t + 1:n_r] <- diag(P)[n_t + 1:n_r] + 1 / tau2_s
    rhs <- numeric(n_t + n_r)
    for (k in 1:N) {
      rhs[ti[k]] <- rhs[ti[k]] + (y[k] - mu) / sig2
      rhs[n_t + ri[k]] <- rhs[n_t + ri[k]] + (y[k] - mu) / sig2
    }
    Sigma <- solve(P); u <- as.numeric(Sigma %*% rhs)
    theta <- u[1:n_t]; s <- u[n_t + 1:n_r]
    resid <- y - mu - theta[ti] - s[ri]
    mu <- mu + mean(resid)
    tau2_t <- max((sum(theta^2) + sum(diag(Sigma)[1:n_t])) / n_t, 1e-8)
    tau2_s <- max((sum(s^2) + sum(diag(Sigma)[n_t + 1:n_r])) / n_r, 1e-8)
    tr <- sum(diag(Sigma)[ti]) + sum(diag(Sigma)[n_t + ri]) +
          2 * sum(Sigma[cbind(ti, n_t + ri)])
    sig2 <- max((sum(resid^2) + tr) / N, 1e-8)   # floor: identical scores
  }
  c(sigma2 = sig2, tau2_skill = tau2_t, tau2_bias = tau2_s)
}

## Adaptive fit: estimate lambdas from the scores, then Huber ALS.
est_adaptive <- function(M) {
  vc <- em_variance_components(M)
  lam_t <- vc[["sigma2"]] / vc[["tau2_skill"]]
  lam_s <- vc[["sigma2"]] / vc[["tau2_bias"]]
  fit <- est_huber_als(M, lam_t = lam_t, lam_s = lam_s)
  fit$lambda_skill <- lam_t; fit$lambda_bias <- lam_s
  fit
}

## ---- rankings from a submissions table --------------------------------
## df: data.frame with scorer_role, scorer_number, partner_number and
## either `overall` or the three axis columns musicality/technique/teamwork.
## Repeated pairings are averaged into one cell (paper-card repeats enter
## as separate rows in the table; the estimator sees their mean).
rankings <- function(df) {
  if (!is.null(df$voided))                       # undone scores stay in the export
    df <- df[!(tolower(as.character(df$voided)) %in% "true"), ]
  if (is.null(df$overall))
    df$overall <- rowMeans(df[, c("musicality", "technique", "teamwork")])
  out <- list()
  for (pool in c("leader", "follower")) {
    sub <- df[df$scorer_role != pool, ]          # pool scored by the other role
    if (!nrow(sub)) next
    raters <- sort(unique(sub$scorer_number))
    dancers <- sort(unique(sub$partner_number))
    M <- matrix(NA_real_, length(raters), length(dancers),
                dimnames = list(raters, dancers))
    agg <- aggregate(overall ~ scorer_number + partner_number, sub, mean)
    M[cbind(match(agg$scorer_number, raters),
            match(agg$partner_number, dancers))] <- agg$overall
    fit <- est_adaptive(M)
    plain <- colMeans(M, na.rm = TRUE)
    out[[pool]] <- data.frame(
      role = pool, number = dancers,
      score = round(fit$mu + fit$skill, 2),
      plain_average = round(plain, 2),
      scores_received = colSums(!is.na(M)),
      row.names = NULL
    )[order(-fit$skill), ]
    attr(out[[pool]], "lambda") <-
      c(skill = fit$lambda_skill, bias = fit$lambda_bias)
  }
  out
}

## ---- command-line use --------------------------------------------------
## Rscript estimator.R submissions.csv   (export from Supabase table editor)
if (sys.nframe() == 0L && !interactive()) {
  args <- commandArgs(trailingOnly = TRUE)
  if (length(args) >= 1) {
    df <- read.csv(args[1])
    for (pool in names(r <- rankings(df))) {
      cat("\n==", pool, "s ==  lambda skill/bias:",
          round(attr(r[[pool]], "lambda"), 2), "\n")
      print(r[[pool]], row.names = FALSE)
    }
  }
}
