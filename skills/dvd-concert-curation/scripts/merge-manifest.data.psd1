# Batch data for Get-MergeManifest.ps1: one batch's curated scope, research
# overrides, owner rulings and review prose. These record that batch's
# decisions, not general rules; the generator logic lives in the script.
@{
	folderSpecs            = @(
		@{ name = 'Beethoven - Piano Concertos (Idil Biret, Antoni Wit)'; soloist = 'Idil Biret'; conductor = 'Antoni Wit' }
		@{ name = 'Beethoven {Solti-Perahia}'; soloist = 'Murray Perahia'; conductor = 'Georg Solti' }
		@{ name = 'Brahms 4; Ravel - La Valse (JPO, Markevitch)'; soloist = $null; conductor = 'Igor Markevitch' }
		@{ name = 'Cluytens at Moscow'; soloist = $null; conductor = 'André Cluytens' }
		@{ name = 'Maazel Beethoven Symphony No.6'; soloist = $null; conductor = 'Lorin Maazel' }
		@{ name = 'Mahler_9_Barenboim_dvd'; soloist = $null; conductor = 'Daniel Barenboim' }
		@{ name = 'MARKEVITCH Classic Archive 10'; soloist = $null; conductor = 'Igor Markevitch' }
		@{ name = 'Mozart - Concertos 2&3 Pianos'; soloist = $null; conductor = $null }
		@{ name = 'Rossini Mendelssohn'; soloist = $null; conductor = $null }
		@{ name = 'Solti in Concert'; soloist = $null; conductor = 'Georg Solti' }
		@{ name = 'Stravinsky - Le Sacre du Printemps; Sibelius - Symphony No.5 (Bernstein)'; soloist = $null; conductor = 'Leonard Bernstein' }
		@{ name = 'Tchaikovsky 6, Shostakovich - Forests (Svetlanov in Japan, DVD9)'; soloist = $null; conductor = 'Evgeny Svetlanov' }
		@{ name = 'Tchaikovsky 6; Moussorgsky - Pictures at the Excibition (NHK, Markevitch)'; soloist = $null; conductor = 'Igor Markevitch' }
		@{ name = 'Tchaikovsky Festival'; soloist = $null; conductor = $null }
		@{ name = 'Tchaikovsky_Gergiev'; soloist = $null; conductor = 'Valery Gergiev' }
		@{ name = 'Wagner Strauss'; soloist = $null; conductor = $null }
		@{ name = 'Yuri Temirkanov Conducts Rachmaninov & Rimsky-Korsakov [2013, Annecy Classic Festival, DVD9]'; soloist = $null; conductor = 'Yuri Temirkanov' }
	)

	researchOverrides      = @{
		'MARKEVITCH Classic Archive 10' = @{
			'4|1'  = @{ chapterName = 'Fireworks'; confidence = 'medium' }
			'4|3'  = @{ chapterName = '1b. Prelude and Dance of the Firebird'; confidence = 'medium' }
			'4|4'  = @{ chapterName = '1c. Variations (Firebird)'; confidence = 'medium' }
			'4|5'  = @{ chapterName = '2. Pantomime I'; confidence = 'medium' }
			'4|6'  = @{ chapterName = '3. Pas de deux (Firebird and Ivan Tsarevich)'; confidence = 'medium' }
			'4|7'  = @{ chapterName = '4. Pantomime II'; confidence = 'medium' }
			'4|8'  = @{ chapterName = '5. Scherzo: Dance of the Princesses'; confidence = 'medium' }
			'4|9'  = @{ chapterName = '6. Pantomime III'; confidence = 'medium' }
			'4|10' = @{ chapterName = '7. Rondo: Khorovod'; confidence = 'medium' }
			'4|11' = @{ chapterName = '8. Infernal Dance'; confidence = 'medium' }
			'4|12' = @{ chapterName = '9. Lullaby (Firebird) / 10. Final Hymn'; confidence = 'medium'; chapterMergeInferred = $true; mergedSections = @(@{ number = '10'; name = 'Final Hymn' }) }
		}
	}

	artworkVenue           = @{
		'Cluytens at Moscow'             = 'Grand Hall, Moscow Conservatory (live), 5 & 9 May 1959'
		'Tchaikovsky_Gergiev'            = 'Salle Pleyel, Paris, 25-29 Jan 2010'
		'Maazel Beethoven Symphony No.6' = 'Beethovenhalle, Bonn, 1995'
		'Solti in Concert'               = 'Gasteig Philharmonie, Munich, 1990'
		'Beethoven {Solti-Perahia}'      = 'Barbican Centre, London, 1987'
	}

	releaseIds             = @{
		'MARKEVITCH Classic Archive 10'                                            = 'EMI DVB 4901109'
		'Mozart - Concertos 2&3 Pianos'                                            = 'Warner Classics 2564 61919-2'
		'Cluytens at Moscow'                                                       = 'Dreamlife/Nihon Monitor DLVC-1117'
		'Maazel Beethoven Symphony No.6'                                           = 'Dreamlife DLVC-1042'
		'Mahler_9_Barenboim_dvd'                                                   = 'C Major/Unitel Classica 703708'
		'Tchaikovsky_Gergiev'                                                      = 'Mariinsky MAR0513'
		'Beethoven {Solti-Perahia}'                                                = 'Arthaus Musik 100 148'
		'Solti in Concert'                                                         = 'Arthaus Musik 100 302'
		'Rossini Mendelssohn'                                                      = 'Sir Georg Solti: The Maestro, Decca 474 3203 / 074 3203 (4 DVDs, 2007)'
		'Tchaikovsky 6, Shostakovich - Forests (Svetlanov in Japan, DVD9)'         = 'NHK Classical 09489AA'
		'Stravinsky - Le Sacre du Printemps; Sibelius - Symphony No.5 (Bernstein)' = 'ICA Classics ICAD5082'
		'Tchaikovsky Festival'                                                     = 'Arthaus 109318 (The Tchaikovsky Cycle)'
	}

	ownerDeletedGroups     = @{
		'Cluytens at Moscow' = @('Bizet - Symphony No. 1 in C major')
	}

	ownerStandaloneGroups  = @{
		'Cluytens at Moscow' = @('Roussel - Bacchus et Ariane, Suite No. 2')
	}

	ownerRulingNotes       = @{
		'Cluytens at Moscow' = @(
			'Bizet Symphony No. 1 (2-movement film) deleted by owner as incomplete — content preserved in title 00.mkv.',
			'Roussel Bacchus et Ariane Suite No. 2 is a single-file work: standalone rename by owner ruling (no remux).',
			'Catalogue: our copy reads Dreamlife DLVC-1117; the same film was also issued by Nihon Monitor as DLVC-8045 (2006, 45 min).',
			'Year 1959 well-sourced: Moscow Conservatory sound-archive CD (SMC CD 0183/0033, CiNii BB24485186) documents Cluytens / Orchestre National de France live in the Grand Hall on 5 & 9 May 1959; CDJapan lists original release year 1959.'
		)
	}

	ownerSoloistSpelling   = @{ 'Andras Schiff' = 'András Schiff' }

	ownerYearDateOverrides = @{
		'Rossini Mendelssohn' = @{
			'Mendelssohn-Bartholdy - Symphony No. 3 in A minor, Op. 56 Scottish' = @{ year = '1979'; date = '1979-10-24' }
			'Mendelssohn-Bartholdy - Violin Concerto in E minor, Op. 64'         = @{ year = '1979'; date = '1979-10-24' }
			'Rossini - Il barbiere di Siviglia Overture'                         = @{ date = '1978-12-06' }
			'Rossini - L''italiana in Algeri Overture'                           = @{ date = '1978-12-06' }
			'Rossini - La scala di seta Overture'                                = @{ date = '1978-12-06' }
			'Rossini - Le siege de Corinthe Overture'                            = @{ date = '1978-12-06' }
			'Rossini - Semiramide Overture'                                      = @{ date = '1978-12-06' }
			'Rossini - La gazza ladra Overture'                                  = @{ date = '1978-12-06' }
			'Mendelssohn-Bartholdy - Symphony No. 4 in A major, Op. 90 Italian'  = @{ date = '1976-06-02' }
		}
	}

	ownerSoloistOverrides  = @{
		'Tchaikovsky 6, Shostakovich - Forests (Svetlanov in Japan, DVD9)' = @{
			'Shostakovich - Song of the Forests, Op. 81' = @('Alexei Maslennikov', 'Alexander Vedernikov')
		}
	}

	# Canonical standalone-source inventory: original rip filenames for every
	# rename-only output. The batch lane renames standalones mid-run before its
	# folder-end record exists; this inventory keeps the manifest census complete
	# at every disk state.
	legacyRenamedSources   = @{
		'Beethoven - Piano Concertos (Idil Biret, Antoni Wit)'                                         = @(
			'T00-01 - Talk - Idil Biret interview - Idil Biret.mkv'
		)
		'Beethoven {Solti-Perahia}'                                                                    = @(
			'T02-01 - Beethoven - Coriolan Overture, Op. 62 - London Symphony Orchestra - 1987.mkv'
		)
		'Brahms 4; Ravel - La Valse (JPO, Markevitch)'                                                 = @(
			'06 - Ravel - La valse, poeme choregraphique - Japan Philharmonic Symphony Orchestra - 1968.mkv'
		)
		'Cluytens at Moscow'                                                                           = @(
			'07 - Roussel - Bacchus et Ariane, Suite No. 2 - Suite No. 2 (complete, single track) - Orchestre National de France - 1959.mkv'
		)
		'Mahler_9_Barenboim_dvd'                                                                       = @(
			'T09-01 - Talk - The Mahler Project.mkv'
		)
		'MARKEVITCH Classic Archive 10'                                                                = @(
			'T00-01 - Wagner - Tannhauser, Overture - Orchestre National de l''ORTF - 1968.mkv'
		)
		'Rossini Mendelssohn'                                                                          = @(
			'02 - Rossini - Il barbiere di Siviglia Overture - Chicago Symphony Orchestra - 1978.mkv'
			'03 - Rossini - L''italiana in Algeri Overture - Chicago Symphony Orchestra - 1978.mkv'
			'04 - Rossini - La scala di seta Overture - Chicago Symphony Orchestra - 1978.mkv'
			'05 - Rossini - Le siege de Corinthe Overture - Chicago Symphony Orchestra - 1978.mkv'
			'06 - Rossini - Semiramide Overture - Chicago Symphony Orchestra - 1978.mkv'
			'07 - Rossini - La gazza ladra Overture - Chicago Symphony Orchestra - 1978.mkv'
		)
		'Stravinsky - Le Sacre du Printemps; Sibelius - Symphony No.5 (Bernstein)'                     = @(
			'T01-01 - Bernstein on Sibelius''s Symphony No. 5 - Interview - 1966.mkv'
			'T02-01 - Bernstein on Stravinsky''s The Rite of Spring - Interview - 1966.mkv'
		)
		'Tchaikovsky Festival'                                                                         = @(
			'01 - Tchaikovsky - 1812, Festival Overture in E-flat major, Op. 49 - Moscow Radio Symphony Orchestra - 1991.mkv'
		)
		'Tchaikovsky_Gergiev'                                                                          = @(
			'T01-01 - Talk - Valery Gergiev interview.mkv'
		)
		'Wagner Strauss'                                                                               = @(
			'02 - Wagner - The Flying Dutchman, Overture - Chicago Symphony Orchestra - 1976.mkv'
			'03 - Wagner - Tannhauser, Overture - Chicago Symphony Orchestra - 1976.mkv'
			'04 - Wagner - Die Meistersinger von Nurnberg, Prelude to Act I - Chicago Symphony Orchestra - 1976.mkv'
			'08 - Strauss - Till Eulenspiegels lustige Streiche, Op. 28 - Chicago Symphony Orchestra.mkv'
			'10 - Strauss - Tod und Verklarung (Death and Transfiguration), Op. 24 - Chicago Symphony Orchestra.mkv'
		)
		'Yuri Temirkanov Conducts Rachmaninov & Rimsky-Korsakov [2013, Annecy Classic Festival, DVD9]' = @(
			'T01-05 - Rachmaninoff - Etude-tableau in A minor, Op. 39 No. 2 - St. Petersburg Philharmonic Orchestra - 2013.mkv'
			'T01-06 - Rachmaninoff - Prelude in G-sharp minor, Op. 32 No. 12 - St. Petersburg Philharmonic Orchestra - 2013.mkv'
			'T01-16 - Elgar - Salut d''amour, Op. 12 - St. Petersburg Philharmonic Orchestra - 2013.mkv'
			'T01-18 - Verdi - La forza del destino, Overture - St. Petersburg Philharmonic Orchestra - 2013.mkv'
		)
	}

	review                 = @{
		folderFlags       = @{ 'MARKEVITCH Classic Archive 10' = @('orchestraVariesByWork') }
		workFlags         = @(
			@{ folder = 'Mozart - Concertos 2&3 Pianos'; workLike = '*K. 242*'; flag = 'thirdPianistInferred' }
		)
		chapterMergeNote  = 'CHAPTER MERGE INFERRED (Lullaby flows into Final Hymn; no separate disc chapter)'
		flagNotes         = @{ thirdPianistInferred = 'Solti as third pianist is not printed on the artwork; kept from tags.json as a flagged inference.' }
		conventionBullets = @(
			'- MARKEVITCH title 04: chapter 2 (17 s Introduction) was never ripped — expected, not flagged. Chapters 1, 3-12 carry the research-resolved names (medici.tv programme + duration matching + NRC/Southbank reviews), confidence medium. Chapter 12 combines Lullaby + Final Hymn (chapterMergeInferred).'
			'- Artwork lane (follow-up #3) corroborated all performers; venue refinements applied. Mahler venue ambiguity RESOLVED: Philharmonie, Berlin (flag dropped).'
			'- Deep-research reconciliation (owner-adjudicated against tags.json + artwork): performers/venues independently verified across all 17 folders; corrections applied = Rossini Scottish/Violin Concerto years 1980->1979 (1979-10-24, Decca 074 3203 booklet track-level) and Svetlanov Song of the Forests vocal soloists (Maslennikov/Vedernikov, NHK catalogue). See reconciliation section below.'
			'- Owner rulings (follow-ups #4/#5): Cluytens Bizet Symphony No. 1 deleted from the project (sources already removed; content preserved in title 00.mkv); Cluytens 1959 well-sourced (yearLowConfidence dropped); Roussel Suite No. 2 = standalone rename.'
		)
		reconciliation    = @(
			'## Deep-research reconciliation (owner-adjudicated)'
			''
			'CONFIRMED, no change: Solti-Perahia (Arthaus 100 148, Barbican 1987); Mahler 9 performers (Barenboim / Staatskapelle Berlin); Mozart performers — K.365 = Barenboim + Schiff, K.242 = + Solti at the third piano (the research agent''s contrary K.365 claim came from a different Barenboim CD release — REJECTED; tags.json back-cover evidence stands); Solti in Concert (programme + BRSO 1990); Bernstein (Rite / Sibelius, LSO 1966); Tchaikovsky Festival (Fedoseyev / Tretyakov / Moscow Radio SO, 1991, Alte Oper Frankfurt — release "The Tchaikovsky Cycle", Arthaus 109318); Gergiev (Salle Pleyel, Jan 2010); Wagner Strauss (Lucia Popp, Oct 1977); Temirkanov (pianist Denis Matsuev); Firebird section list independently re-confirmed — caveat: the physical booklet''s exact 12-chapter labels were never transcribed publicly, so chapterMergeInferred is KEPT on the final chapter.'
			''
			'CORRECTIONS APPLIED:'
			'- Rossini Mendelssohn: Symphony No. 3 "Scottish" and Violin Concerto years 1980 -> 1979, performanceDate 1979-10-24 (Decca 074 3203 booklet track-level transcription; tags.json CiNii-based 1980 was less specific). Rossini overtures confirmed 1978-12-06; Italian confirmed 1976-06-02 (dates added). Release ID: Sir Georg Solti: The Maestro, Decca 474 3203 / 074 3203 (4 DVDs, 2007).'
			'- Svetlanov in Japan: Song of the Forests vocal soloists added — Alexei Maslennikov (tenor), Alexander Vedernikov (bass) — per NHK catalogue (nhk-ep.com h09489AA). Venue NHK Hall, Tokyo and date 1978-10-21 confirmed. Release ID: NHK Classical 09489AA.'
			'- Mahler 9: venueAmbiguous RESOLVED — Philharmonie, Berlin (Naxos/EuroArts/MusicWeb catalogue + review), 2009-04-05; flag dropped, year 2009 unchanged.'
			'- Bernstein: venue Fairfield Halls, Croydon and date 1966-11-27 confirmed; release ID ICA Classics ICAD5082 added.'
		)
		closingNotes      = @(
			''
			'Spelling: GATE 1 owner ruling applied — "András Schiff" (accented) in both Mozart outputs; tags.json source value was ASCII "Andras Schiff".'
			''
			'Talk extras: Biret interview carries tags soloist Idil Biret only (no conductor). Mahler/Gergiev/Bernstein talk items have empty tags performers, so the curated folder conductor was applied as a flagged fallback — confirm or drop at the gate.'
		)
	}
}
