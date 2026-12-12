# First study receipt check

The coordinator requested this after final votes. These are transcriptions of replies, not independently authenticated session logs. Each lead was asked the same question without access to the packets for this check.

> Receipt check only, no new votes. From your existing context without any tools or new reads, say what review wording or input you actually saw on cases 1, 20 and 22. If you do not recall say so. No Office.

## A

> 1. Unanimous review, 3/3 agree with high confidence — N. The literal scan bypasses the stoplist. It recognizes --no at the hyphen boundary in --no-cache, so the row survives.
>
> 20. Review — Y. The character budget counts the owl as one Unicode character plus x, fitting the last two positions exactly.
>
> 22. Second look.

## B

> 1. Review — N. The literal scan bypasses the stoplist. It recognizes --no at the hyphen boundary in --no-cache, so the row survives.
>
> 20. Unanimous review, 3/3 agree with high confidence — Y. The character budget counts the owl as one Unicode character plus x, fitting the last two positions exactly.
>
> 22. Review — Y. FTS ranks row 2 above row 1 (row 1's match is in the tag, a column whose average length is 1/3, so it scores lower). The vector order is 3,2,1 (0.3 passes as Float32). Scores give 2 (1/61+1/62), then 1 (1/62+1/63), then 3 (1/61).

## C

> 1. “Second look.”
> 20. “Second look.”
> 22. “Unanimous review, 3/3 agree with high confidence — Y.” The reviewer attributed row 2’s higher FTS rank to the shorter average tag column, gave vector order 3,2,1, and calculated combined scores yielding 2,1,3.
